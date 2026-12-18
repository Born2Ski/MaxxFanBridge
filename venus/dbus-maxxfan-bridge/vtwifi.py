"""VanTurtle Smart Controller with VanTurtle's WiFi firmware, over MQTT (hardware option W).

The controller sits in the fan, presses the fan's keys through the RJ45 wall-control jack and
measures the fan's current. Its MQTT interface has one topic per field, used in both
directions: it publishes its state there (QoS 1) and acts on what others publish there. The
topics are typed into the controller's web page, all under one prefix
(hardware/vanturtle-smart-controller.md). Its state is not retained (seen on the Pi with the
Keuken controller), and it does not repeat it: between changes only the keepalive comes.

  <prefix>/on     0/1     state and command   fan running, sensed by the controller
  <prefix>/speed  1..10   state and command
  <prefix>/dir    0/1     state and command   the controller's own guess; may be a toggle
  <prefix>/auto   0/1     state and command   auto mode, sensed; may be a toggle
  <prefix>/lid    any     command only        toggles the lid; nothing reports its position
  <prefix>/alive  1       state only          every 60 s

Consequences handled here:
- The driver hears its own commands back on the same topics; those echoes are dropped.
- The controller ignores everything it receives for a moment after each of its own publishes
  ("echo suppress"). So commands go out one at a time, and only after the controller has been
  quiet for quiet_s.
- A touch becomes a *wish*, shown on screen until the controller reports that value. Without
  a report within confirm_s, on/off and speed are sent once more; after that the wish is
  dropped and the screen shows the last report again. Direction, lid and Auto are never
  repeated: they are, or may be, toggles (VanTurtle's web app toggles Auto), and a repeat
  would undo the first. Wishes are never re-sent after a report, so the driver does not
  fight the keypad or the remote.
- Direction: VanTurtle says "0 = maybe forward, 1 = maybe reverse". The driver takes 0 as
  intake and 1 as exhaust; dir_swapped (swap_direction in config.ini) turns that round.
- The lid is a belief, kept in the state file; on the very first start it is assumed closed.
  It is toggled only when the wish differs from the belief, and never sooner than
  lid_settle_s after the last lid movement. on_opens_lid and off_closes_lid say whether the fan
  moves the lid itself when it starts or stops (the Keuken fan closes it when it stops).
- The last values the controller reported are kept in the state file too. After a restart the
  card shows them until the controller reports again; the sending logic only uses live reports.
- After the Pi starts (a power cut, a reboot), the first time the controller is heard, the fan
  is switched off and the lid closed, as Rijden does (owner's rule), once the controller is
  quiet; a touch cancels it. Linux's boot id, kept in the state file, tells a start of the Pi
  from a restart of the driver alone (an update, a config change), which moves nothing.
  This power-up goes in steps (POWER_UP_STEPS), and the step is kept in the state file: a
  dropped connection or a driver restart only pauses it. Without that, a drop in the seconds
  between "on" and "off" left the fan running with its lid open.
  A fan that closes its lid when it stops (off_closes_lid) never gets a lid toggle from the
  power-up: a toggle opens the lid when the belief is wrong (keypad, remote, a lost toggle),
  while a stop closes it whatever the belief. So if its lid is believed open and the
  controller has not reported it running, it is switched on first (nothing changes if it still
  runs, e.g. when the Pi alone lost power) and off once the lid has had time to open (owner's
  choice). Other fans are switched off, then the lid is toggled if it is believed open.
  A power-up command that gets no answer is tried again once the controller is heard again
  (after a WiFi drop). After POWER_UP_TRIES unanswered tries of "on" the fan is switched off
  anyway (a controller that reports only changes says nothing when the fan runs already);
  after as many of "off" the power-up gives up.
- Online means a live (not retained) message arrived within alive_timeout_s.

Everything runs on the D-Bus main loop: the driver calls on_message() for each MQTT message,
command() for each GUI touch and tick() once a second.
"""

import json
import logging
import os
import time

log = logging.getLogger("dbus-maxxfan-bridge")

LEAF = {"on": "on", "speed": "speed", "dir": "dir", "mode": "auto"}  # driver key -> topic leaf
KEY = {leaf: key for key, leaf in LEAF.items()}
ORDER = ("mode", "on", "lid", "dir", "speed")  # leave Auto first; speed and direction last
RESENDABLE = ("on", "speed")  # absolute: sending twice is harmless. Auto may be a toggle
TRUE = ("1", "true", "on", "yes")
FALSE = ("0", "false", "off", "no")
BOOT_ID = "/proc/sys/kernel/random/boot_id"  # Linux: a new random id at every start
# Steps of the switch-off after a Pi start: decide; switch on (a fan that closes its lid
# itself, lid believed open); switch off; toggle the lid (other fans, lid believed open)
POWER_UP_STEPS = ("start", "run", "stop", "lid")
POWER_UP_TRIES = 3  # unanswered tries of a power-up command, each after the controller spoke again


def read_boot_id(path=BOOT_ID):
    """This start of the Pi, or None where the system has no boot id."""
    try:
        with open(path) as f:
            return f.read().strip() or None
    except OSError:
        return None


def valid(key, value):
    """A value in driver terms (speed in %), as kept in the state file."""
    if type(value) is not int:
        return False
    return value in range(10, 101, 10) if key == "speed" else value in (0, 1)


def parse(key, payload):
    """Controller payload -> driver value (speed in %), or None if it makes no sense."""
    text = payload.strip().lower()
    if key != "speed":
        if text in TRUE:
            return 1
        if text in FALSE:
            return 0
    try:
        number = float(text)
    except ValueError:
        return None
    if number != int(number):
        return None
    number = int(number)
    if key == "speed":
        return number * 10 if 1 <= number <= 10 else None
    return number if number in (0, 1) else None


def encode(key, value):
    return str(value // 10) if key == "speed" else str(int(value))


class VtWifiFan:
    def __init__(self, fan_id, prefix, publish, report, set_online, state_file=None,
                 on_opens_lid=None, off_closes_lid=None, lid_settle_s=12.0, confirm_s=10.0,
                 quiet_s=2.0, alive_timeout_s=150.0, echo_s=5.0, dir_swapped=False, boot_id=None,
                 clock=time.monotonic):
        self.id, self.prefix = fan_id, prefix.rstrip("/")
        self._publish, self.report, self._set_online = publish, report, set_online
        self.state_file = state_file
        self.on_opens_lid = on_opens_lid  # True / False / None = not known yet
        self.off_closes_lid = off_closes_lid  # the same for stopping (the Keuken fan: yes)
        self.lid_settle_s, self.confirm_s, self.quiet_s = lid_settle_s, confirm_s, quiet_s
        self.alive_timeout_s, self.echo_s = alive_timeout_s, echo_s
        self.dir_swapped = dir_swapped  # controller's dir 0 means exhaust
        self.clock = clock

        self.reported = dict.fromkeys(LEAF)  # last value the controller published
        self.wish = {}  # key -> value the user asked for and the fan has not confirmed yet
        self.inflight = None  # [key, value, deadline, resends left] of the command sent last
        self.echoes = {}  # leaf -> [[payload, expiry], ...] for our own publishes
        self.lid = 0  # belief: 1 open, 0 closed. First start: assumed closed (SETUP.md)
        self.last_lid_motion = None
        self.last_live = None  # last message from the controller (not our echo)
        self.last_sent = None
        self.online = False
        self.saved = {}  # last reported values, also from before a restart: only shown
        self.boot_id = boot_id  # this start of the Pi; None: unknown, nothing is done at start
        self.last_boot = None  # the start of the Pi when this controller was first heard
        self.power_up = None  # step of the switch-off after a Pi start (POWER_UP_STEPS), kept
        self._pu_auto_asked = False  # Auto (maybe a toggle) is left once per power-up at most
        self._power_up_try_reset()
        self._load()
        self._show_all()  # the remembered values, greyed until the controller speaks

    def __repr__(self):
        return "VtWifiFan(%s, %s)" % (self.id, self.prefix)

    # ---- MQTT -> fan -------------------------------------------------------

    def on_message(self, leaf, payload, retained=False):
        now = self.clock()
        if not retained:
            if self._is_echo(leaf, payload, now):
                return
            self.last_live = now
            if not self.online:
                self.online = True
                self._set_online(True)
                self._show_all()
                log.info("%s: controller online at %s", self.id, self.prefix)
                self._first_contact_since_boot()
        key = KEY.get(leaf)
        if key is None:
            return  # alive, voltage, current, power, anything else
        value = parse(key, payload)
        if value is None:
            log.warning("%s: bad payload %r on %s/%s", self.id, payload, self.prefix, leaf)
            return
        if key == "dir" and self.dir_swapped:
            value = 1 - value
        old = self.reported[key]
        if old is None:
            old = self.saved.get(key)  # not heard since the restart: what it reported before
        self.reported[key] = value
        if self.saved.get(key) != value:
            self.saved[key] = value
            self._save()
        if not retained and old == 0 and value == 1:
            self._started(key, now)
        elif not retained and key == "on" and old == 1 and value == 0:
            self._stopped(now)
        if self.inflight and self.inflight[0] == key and self.inflight[1] == value:
            self.inflight = None  # confirmed
        if self.wish.get(key) == value and not (self.inflight and self.inflight[0] == key):
            del self.wish[key]
        if key not in self.wish:
            self.report(key, value)

    def _started(self, key, now):
        """The fan started or entered Auto. Auto starts the fan and opens the lid; switching on
        opens it when on_opens_lid says so. Either way the lid may be moving now."""
        if key == "on" and self.on_opens_lid is not True:
            if self.on_opens_lid is None:
                self.last_lid_motion = now
            return
        if key in ("on", "mode"):
            self.last_lid_motion = now
            if self.lid != 1:
                self.lid = 1
                self._save()
                if "lid" not in self.wish:
                    self.report("lid", 1)

    def _stopped(self, now):
        """The fan stopped. When off_closes_lid says so, the fan closes the lid by itself: a
        lid toggle now would open it again. Not known: the lid may be moving now."""
        if self.off_closes_lid is False:
            return
        self.last_lid_motion = now
        if self.off_closes_lid and self.lid != 0:
            self.lid = 0
            self._save()
            if "lid" not in self.wish:
                self.report("lid", 0)

    def _first_contact_since_boot(self):
        """After a power cut nobody knows what the fan did: the first time the controller is
        heard after the Pi started, switch the fan off and close the lid (in _pump, once the
        controller is quiet). Nothing remembered (a fresh install, the update from v2.2) is no
        power cut: the boot is only noted."""
        if self.boot_id is None or self.boot_id == self.last_boot:
            return  # boot unknown, or heard before since the Pi started: a driver restart
        if self.last_boot is not None:
            self.saved = {}  # from before the power cut: no guide to what the fan does now
            self.power_up = "start"  # in _pump, once the controller is quiet
            self._pu_auto_asked = False
            self._power_up_try_reset()
        self.last_boot = self.boot_id
        self._save()

    def broker_lost(self):
        self._go_offline("MQTT broker connection lost")

    # ---- GUI -> fan --------------------------------------------------------

    def command(self, key, value):
        if self.power_up:
            log.info("%s: power-up cancelled by a touch", self.id)
            self._power_up_go(None)  # someone is there and decides
        self._add_wish(key, int(value))
        self._pump(self.clock())

    def _add_wish(self, key, value):
        if key == "mode" and value == 1:
            for other in [k for k in self.wish if k != "mode"]:
                del self.wish[other]  # the fan's thermostat takes over
                self._show(other)
        elif key != "mode" and self.wish.get("mode", self.reported["mode"]) == 1:
            self.wish["mode"] = 0  # touching a manual control leaves Auto first
            self.report("mode", 0)
        self.wish[key] = value
        self.report(key, value)

    # ---- sending, one command at a time ------------------------------------

    def _pump(self, now):
        if not self.online:
            return
        quiet = all(t is None or now - t >= self.quiet_s for t in (self.last_live, self.last_sent))
        if self.inflight:
            key, value, deadline, resends = self.inflight
            if now < deadline:
                return
            still_wanted = self.wish.get(key) == value  # not replaced or cancelled meanwhile
            if resends and still_wanted:
                if quiet:
                    log.info("%s: no confirmation of %s=%s, sending again", self.id, key, value)
                    self._publish_leaf(LEAF[key], self._encode(key, value), now)
                    self.inflight = [key, value, now + self.confirm_s, resends - 1]
                return
            self.inflight = None
            if still_wanted:
                log.warning("%s: controller did not confirm %s=%s", self.id, key, value)
                del self.wish[key]
                self._show(key)
        if self.reported["mode"] == 1 and "mode" not in self.wish:
            for key in list(self.wish):  # Auto could not be left: manual keys would do nothing
                del self.wish[key]
                self._show(key)
        if not quiet:
            return
        if self.power_up and not self.wish:
            self._power_up_step(now)
        for key in ORDER:
            if key not in self.wish:
                continue
            target = self.wish[key]
            if key == "lid":
                if target == self.lid:
                    del self.wish[key]
                    continue
                if self.last_lid_motion is not None and now - self.last_lid_motion < self.lid_settle_s:
                    continue  # still travelling; try again on a later tick
                self._publish_leaf("lid", "1", now)  # any value toggles the lid
                self.lid, self.last_lid_motion = target, now
                del self.wish[key]
                self._save()
                return
            if target == self.reported[key]:
                del self.wish[key]
                continue
            self._publish_leaf(LEAF[key], self._encode(key, target), now)
            self.inflight = [key, target, now + self.confirm_s, 1 if key in RESENDABLE else 0]
            if key == "on" and target == 1 and self.on_opens_lid is not False:
                self.last_lid_motion = now
            if key == "on" and target == 0 and self.off_closes_lid is not False:
                self.last_lid_motion = now  # a lid toggle waits until the stop is reported
            return

    # ---- the switch-off after a Pi start, one step at a time ----------------

    def _power_up_step(self, now):
        """Runs when the controller is online and quiet and nothing is wished or in flight."""
        closes = bool(self.off_closes_lid)
        if self.power_up == "start":
            on = self.reported["on"]  # what the controller said since the driver started, or None
            if closes and self.lid == 1 and on != 1:
                log.info("%s: first contact since the Pi started: fan on, then off, so that it "
                         "closes its lid itself", self.id)
                self._power_up_go("run")
            elif closes and self.lid == 0 and on == 0:
                log.info("%s: first contact since the Pi started: fan off, lid closed already", self.id)
                self._power_up_go(None)
                return
            else:
                log.info("%s: first contact since the Pi started: fan off, lid closed", self.id)
                self._power_up_go("stop")
        if self.power_up == "run":
            if not self._power_up_on(1, now):
                return
            if self.last_lid_motion is not None and now - self.last_lid_motion < self.lid_settle_s:
                return  # the lid is still opening
            log.info("%s: power-up: fan off, it closes its lid itself", self.id)
            self._power_up_go("stop")
        if self.power_up == "stop":
            if not self._power_up_on(0, now):
                return
            self._power_up_go(None if closes else "lid")  # the stop closed it, or a toggle does
        if self.power_up == "lid":
            if self.lid == 0:
                self._power_up_go(None)
            else:
                self._add_wish("lid", 0)  # a toggle, once the fan's own lid motion has settled

    def _power_up_on(self, target, now):
        """True once the controller reports on=target (or, for on, after POWER_UP_TRIES); until
        then asks for it, and after a try without an answer asks again once the controller is
        heard again."""
        if self.reported["on"] == target or self._pu_taken == target:
            return True
        if self._pu_asked is not None:  # asked, and the wish is gone without that report
            if self._pu_unanswered is None:
                self._pu_unanswered = now
                self._pu_tries += 1
                if self._pu_tries >= POWER_UP_TRIES:
                    if target == 0:
                        log.warning("%s: power-up given up: off not confirmed", self.id)
                        self._power_up_go(None)
                        return False
                    log.warning("%s: power-up: on not confirmed, switching off anyway", self.id)
                    self._pu_taken = 1  # switching off is the safe way on
                    self.reported["on"] = None  # unknown now: "off" is sent whatever was reported
                    self.saved["on"] = 1  # it may run (unreported): its "off" counts as a stop
                    return True
            if self.last_live is None or self.last_live <= self._pu_unanswered:
                return False  # lost on the WiFi, perhaps: wait until the controller speaks again
        if self.reported["mode"] == 1:
            if self._pu_auto_asked:
                log.warning("%s: power-up given up: the fan stays in Auto", self.id)
                self._power_up_go(None)
                return False
            self._pu_auto_asked = True  # _add_wish leaves Auto first
        self._pu_asked, self._pu_unanswered = now, None
        self._add_wish("on", target)
        return False

    def _power_up_go(self, step):
        self.power_up = step
        if step is None:
            self._pu_auto_asked = False
        self._power_up_try_reset()
        self._save()

    def _power_up_try_reset(self):
        self._pu_asked = None  # when the power-up last asked for "on"
        self._pu_unanswered = None  # when that was found unanswered
        self._pu_tries = 0
        self._pu_taken = None  # 1: "on" never confirmed, the power-up goes on to "off" anyway

    def _encode(self, key, value):
        if key == "dir" and self.dir_swapped:
            value = 1 - value
        return encode(key, value)

    def _publish_leaf(self, leaf, payload, now):
        self.echoes.setdefault(leaf, []).append([payload, now + self.echo_s])
        self.last_sent = now
        self._publish("%s/%s" % (self.prefix, leaf), payload)

    def _is_echo(self, leaf, payload, now):
        waiting = [e for e in self.echoes.get(leaf, ()) if e[1] > now]
        for i, (sent, _expiry) in enumerate(waiting):
            if sent == payload.strip():
                del waiting[i]
                self.echoes[leaf] = waiting
                return True
        self.echoes[leaf] = waiting
        return False

    # ---- once a second -----------------------------------------------------

    def tick(self):
        now = self.clock()
        if self.online and now - self.last_live > self.alive_timeout_s:
            self._go_offline("no keepalive for %d s" % self.alive_timeout_s)
        self._pump(now)

    def _go_offline(self, why):
        if not self.online:
            return
        self.online = False
        self.inflight = None
        self._power_up_try_reset()  # the step is kept: it goes on when the controller is back
        wished = list(self.wish)
        self.wish.clear()
        for key in wished:
            self._show(key)
        self._set_online(False)
        log.warning("%s: controller offline (%s)", self.id, why)

    def _show(self, key):
        if key == "lid":
            value = self.lid
        else:
            value = self.reported.get(key)
            if value is None:  # not heard since the restart: what it reported before
                value = self.saved.get(key)
        if value is not None:
            self.report(key, value)

    def _show_all(self):
        for key in ORDER:
            if key not in self.wish:
                self._show(key)

    # ---- persistence: the lid belief, the last reports, the start of the Pi, the power-up ----

    def _load(self):
        if not self.state_file:
            return
        try:
            with open(self.state_file) as f:
                saved = json.load(f)
            if saved.get("lid") in (0, 1):
                self.lid = saved["lid"]
            reported = saved.get("reported")
            if isinstance(reported, dict):
                self.saved = {k: v for k, v in reported.items() if k in LEAF and valid(k, v)}
            if isinstance(saved.get("boot"), str):
                self.last_boot = saved["boot"]
            if saved.get("power_up") in POWER_UP_STEPS:  # a driver restart in the middle of it
                self.power_up = saved["power_up"]
        except (OSError, ValueError, AttributeError):
            pass

    def _save(self):
        if not self.state_file:
            return
        try:
            tmp = self.state_file + ".tmp"
            with open(tmp, "w") as f:
                json.dump({"lid": self.lid, "reported": self.saved, "boot": self.last_boot,
                           "power_up": self.power_up}, f)
            os.replace(tmp, self.state_file)
        except OSError as e:
            log.warning("%s: cannot save state: %s", self.id, e)
