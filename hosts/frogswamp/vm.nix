# Overrides for `just vm`: run the real config in QEMU without real secrets or hardware.
{ lib, ... }:
{
  virtualisation = {
    memorySize = 4096;
    cores = 4;
    diskSize = 20480;
    forwardPorts = [
      {
        from = "host";
        host.port = 2222;
        guest.port = 22;
      }
    ];
  };
  sops.secrets = lib.mkForce { };
  environment.etc."vm-dummy-secret".text = "vm-dummy";
  environment.etc."vm-homepage-env".text = "HOMEPAGE_VAR_HA_TOKEN=x\nHOMEPAGE_VAR_JELLYFIN_KEY=x\n";
  frogswamp = {
    lan.address = lib.mkForce null;
    adminPasswordHashFile = lib.mkForce null;
    tailscale.enable = lib.mkForce false;
    arr.enable = lib.mkForce false;
    mediaProvision.enable = lib.mkForce false;
    mediaJanitor.enable = lib.mkForce false;
    mediaNotify.enable = lib.mkForce false;
    acestream.enable = lib.mkForce false; # needs the internet for its image
    matterServer.enable = lib.mkForce false; # same
    musicAssistant.enable = lib.mkForce false; # same
    twinkly.music.enable = lib.mkForce false; # same
    ps5Mqtt.enable = lib.mkForce false; # same
    workCalendar.enable = lib.mkForce false; # same
    nutrition.enable = lib.mkForce false; # same
    carLog.enable = lib.mkForce false; # same
    telegram.enable = lib.mkForce false; # same, and the bot token is a real secret
    football = {
      kodi.passwordFile = lib.mkForce "/etc/vm-dummy-secret";
      haTokenFile = lib.mkForce "/etc/vm-dummy-secret";
    };
    qbittorrent.webuiPasswordHashFile = lib.mkForce "${../../tests/fixtures/qbittorrent-password-hash}";
    backup.local.enable = lib.mkForce false;
    backup.b2.enable = lib.mkForce false;
    samba.passwordFile = lib.mkForce "/etc/vm-dummy-secret";
    jellyfin.apiKeyFile = lib.mkForce null; # no library rescan in the VM
    homepage.environmentFile = lib.mkForce "/etc/vm-homepage-env";
    homeAssistant = {
      secretsFile = lib.mkForce "${../../tests/fixtures/ha-secrets.yaml}";
      haTokenFile = lib.mkForce "/etc/vm-dummy-secret";
    };
    mqtt = {
      zigbee2mqtt.enable = lib.mkForce false;
      haPasswordFile = lib.mkForce "/etc/vm-dummy-secret";
      z2mPasswordFile = lib.mkForce "/etc/vm-dummy-secret";
      lanClients.tasmota.passwordFile = lib.mkForce "/etc/vm-dummy-secret";
    };
    voice = {
      claudeTokenFile = lib.mkForce "/etc/vm-dummy-secret";
      haTokenFile = lib.mkForce "/etc/vm-dummy-secret";
    };
    monitoring = {
      adminUserFile = lib.mkForce "/etc/vm-dummy-secret";
      adminPasswordFile = lib.mkForce "/etc/vm-dummy-secret";
      secretKeyFile = lib.mkForce "/etc/vm-dummy-secret";
      haTokenFile = lib.mkForce "/etc/vm-dummy-secret";
    };
    # Later tasks add service overrides here.
  };
}
