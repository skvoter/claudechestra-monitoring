# Running monitoring as a launchd user agent

`com.claudechestra.monitoring.plist` runs `claudechestra-monitoring serve` as a launchd user
agent, separate from the core daemon's agent (`com.claudechestra.core`), so it keeps answering,
and reports the daemon as down, when the daemon crashes or stops. It starts when you log in, and
launchd restarts it after a crash or a failed start (a non-zero exit; `KeepAlive` with
`SuccessfulExit = false`), at most once a minute (`ThrottleInterval`). A clean exit (0) is not
restarted.

It serves `http://127.0.0.1:8765/` (the dashboard) and the JSON API on this Mac only: a
`[monitoring] host` that is not a loopback address is refused at start.

## Before installing

From the monitoring checkout, in a terminal:

```sh
make install
make run      # Ctrl-C to stop; open http://127.0.0.1:8765/ while it runs
```

## Install

The plist is a template: replace `__HOME__` with your home folder and `__MONITORING__` with the
path of this checkout. From the monitoring checkout:

```sh
mkdir -p ~/Library/Logs/claudechestra ~/Library/LaunchAgents
sed -e "s|__HOME__|$HOME|g" -e "s|__MONITORING__|$PWD|g" deploy/com.claudechestra.monitoring.plist \
  > ~/Library/LaunchAgents/com.claudechestra.monitoring.plist
plutil -lint ~/Library/LaunchAgents/com.claudechestra.monitoring.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.claudechestra.monitoring.plist
```

## Status, restart, logs

```sh
launchctl print gui/$(id -u)/com.claudechestra.monitoring        # state, pid, last exit code
launchctl kickstart -k gui/$(id -u)/com.claudechestra.monitoring # restart (e.g. after an update)
tail -f ~/Library/Logs/claudechestra/monitoring.log              # log (rotated, 5 × 1 MB)
cat ~/Library/Logs/claudechestra/monitoring-launchd.log          # crash output, if any
```

## Uninstall

```sh
launchctl bootout gui/$(id -u)/com.claudechestra.monitoring
rm ~/Library/LaunchAgents/com.claudechestra.monitoring.plist
```
