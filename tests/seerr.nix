{ pkgs, ... }:
pkgs.testers.runNixOSTest {
  name = "seerr";
  nodes.server = {
    imports = [ ../modules ];
    virtualisation.memorySize = 2048;
    frogswamp = {
      adminUser = "pupsich";
      seerr.enable = true;
    };
  };
  testScript = ''
    server.wait_for_unit("seerr.service")
    server.wait_for_open_port(5055)
    # a fresh install answers with the setup wizard's public settings
    server.wait_until_succeeds("curl -sf http://127.0.0.1:5055/api/v1/settings/public | grep -q '\"initialized\":false'", timeout=120)
    server.succeed("test -d /var/lib/private/seerr/db")
  '';
}
