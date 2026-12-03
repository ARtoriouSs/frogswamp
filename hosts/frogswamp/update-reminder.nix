{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:
let
  maxDays = 30;
in
{
  # Updates stay manual (see README), so nothing breaks unattended; this only says when they are late
  systemd = lib.mkIf config.frogswamp.telegram.enable {
    services.update-reminder = {
      description = "Telegram reminder when nixpkgs is older than ${toString maxDays} days";
      serviceConfig = {
        Type = "oneshot";
        DynamicUser = true;
      };
      path = [
        pkgs.curl
        pkgs.jq
      ];
      script = ''
        days=$(( ($(date +%s) - ${toString inputs.nixpkgs.lastModified}) / 86400 ))
        if [ "$days" -le ${toString maxDays} ]; then
          echo "nixpkgs is $days days old"
          exit 0
        fi
        jq -n --arg days "$days" '{audience: "admin", title: "Server updates are late",
          message: "The system packages are \($days) days old. Run just update and just ha-bump, and check the other container images"}' |
          curl -fsS -m 30 -H "Content-Type: application/json" --data-binary @- \
            http://127.0.0.1:${toString config.frogswamp.telegram.notifyPort}/notify
      '';
    };
    timers.update-reminder = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = "Mon 10:00";
        Persistent = true;
      };
    };
  };
}
