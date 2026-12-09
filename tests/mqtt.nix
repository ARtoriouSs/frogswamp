{ pkgs, ... }:
pkgs.testers.runNixOSTest {
  name = "mqtt";
  nodes.server =
    { pkgs, ... }:
    {
      imports = [ ../modules ];
      environment.systemPackages = [ pkgs.mosquitto ];
      frogswamp = {
        adminUser = "pupsich";
        mqtt = {
          enable = true;
          haPasswordFile = toString (pkgs.writeText "ha" "ha-secret");
          z2mPasswordFile = toString (pkgs.writeText "z2m" "z2m-secret");
          ps5PasswordFile = toString (pkgs.writeText "ps5" "ps5-secret");
          lanClients.tasmota = {
            passwordFile = toString (pkgs.writeText "tasmota" "tasmota-secret");
            acl = [ "readwrite tele/#" ];
          };
          zigbee2mqtt.enable = false; # no dongle in the VM
        };
      };
    };
  testScript = ''
    server.wait_for_unit("mosquitto.service")
    server.wait_for_open_port(1883)
    pub = "mosquitto_pub -h 127.0.0.1 -t test/topic -m hi"
    server.succeed(f"{pub} -u ha -P ha-secret")
    server.succeed(f"{pub} -u z2m -P z2m-secret")
    server.succeed(f"{pub} -u ps5 -P ps5-secret")
    server.fail(f"{pub}")                        # anonymous rejected
    server.fail(f"{pub} -u ha -P wrong")         # bad password rejected
    # listens only on localhost
    server.fail("ss -ltn | grep ':1883' | grep -v '127.0.0.1'")

    # LAN listener: on all addresses, only for its own users
    server.wait_for_open_port(1884)
    server.succeed("ss -ltn | grep '0.0.0.0:1884'")
    lan_ip = server.succeed("ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1").strip()
    lan_pub = f"mosquitto_pub -h {lan_ip} -p 1884 -t tele/plug/STATE -m hi"
    server.succeed(f"{lan_pub} -u tasmota -P tasmota-secret")
    server.fail(f"{lan_pub} -u ha -P ha-secret")
    server.fail(f"{lan_pub}")
    server.fail("mosquitto_pub -h 127.0.0.1 -t test/topic -m hi -u tasmota -P tasmota-secret")
  '';
}
