{ config, lib, ... }:
let
  cfg = config.frogswamp.printing;
  # the ipp backend waits days for a printer that is off by default; after 2 min it gives up
  # and abort-job drops the job, so nothing prints hours later
  jobUri = "${cfg.uri}${if lib.hasInfix "?" cfg.uri then "&" else "?"}contimeout=120";
in
{
  options.frogswamp.printing = {
    enable = lib.mkEnableOption "CUPS on localhost with the HP Tango X queue, for the Telegram bot";
    uri = lib.mkOption {
      type = lib.types.str;
      example = "ipp://192.168.101.50/ipp/print";
      description = "IPP address of the printer";
    };
    queue = lib.mkOption {
      type = lib.types.str;
      default = "tango";
      internal = true;
      description = "CUPS queue name";
    };
  };

  config = lib.mkIf cfg.enable {
    services.printing = {
      enable = true;
      # listens on localhost:631 only (the default) and the firewall stays closed
      defaultShared = false;
      browsed.enable = false;
      # printed documents don't stay in /var/spool/cups
      extraConf = "PreserveJobFiles No";
    };

    hardware.printers = {
      ensurePrinters = [
        {
          name = cfg.queue;
          # plain: lpadmin -m everywhere sends the query part to the printer, and it refuses it
          deviceUri = cfg.uri;
          model = "everywhere";
        }
      ];
      ensureDefaultPrinter = cfg.queue;
    };

    # lpadmin -m everywhere asks the printer for its settings, so a sleeping printer at deploy
    # fails this unit until the next try
    systemd.services.ensure-printers.serviceConfig = {
      Restart = "on-failure";
      RestartSec = "10min";
      # ppdOptions only sets PPD defaults, the error policy is a queue setting
      ExecStartPost = "${config.services.printing.package}/bin/lpadmin -p ${cfg.queue} -v ${jobUri} -o printer-error-policy=abort-job";
    };
  };
}
