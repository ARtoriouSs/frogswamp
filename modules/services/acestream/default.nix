{ config, lib, ... }:
let
  cfg = config.frogswamp.acestream;
  # The image's appuser is 1000, which is the admin user on the host, so the container gets its own range of IDs
  idBase = 100000;
  engineUid = idBase + 1000;
  stopRules = ''
    ip46tables -w -D OUTPUT -m owner --uid-owner ${toString engineUid} -j acestream-out 2>/dev/null || true
    ip46tables -w -F acestream-out 2>/dev/null || true
    ip46tables -w -X acestream-out 2>/dev/null || true
  '';
in
{
  options.frogswamp.acestream = {
    enable = lib.mkEnableOption "Ace Stream engine with its HTTP proxy";
    image = lib.mkOption {
      type = lib.types.str;
      default = (import ./image.nix).image;
    };
    port = lib.mkOption {
      type = lib.types.port;
      default = 6878;
      readOnly = true;
      description = "HTTP port: /ace/getstream?id=… (MPEG-TS) and /ace/manifest.m3u8?id=… (HLS); fixed by the engine";
    };
  };

  config = lib.mkIf cfg.enable {
    virtualisation = {
      podman.enable = true;
      oci-containers.backend = "podman";
      oci-containers.containers.acestream = {
        inherit (cfg) image;
        # without this the engine only answers requests from inside the container
        environment.ALLOW_REMOTE_ACCESS = "yes";
        # host network, like Home Assistant: the podman bridge had no DNS or internet here,
        # and peers reach the P2P port (8621) directly, without a second NAT
        extraOptions = [
          "--network=host"
          # closed-source engine from a third-party image: the image already runs it as appuser;
          # also take away every capability and any way to gain new ones (setuid)
          "--cap-drop=ALL"
          "--security-opt=no-new-privileges"
          "--uidmap=0:${toString idBase}:65536"
          "--gidmap=0:${toString idBase}:65536"
        ];
      };
    };
    networking.firewall = {
      allowedTCPPorts = [
        cfg.port
        8621
      ];
      allowedUDPPorts = [ 8621 ];
      # The engine shares the host network, and many services on localhost and the LAN have no login. It may answer
      # the TV and the football page (established), ask for DNS, reach itself (its own ports and random high ones)
      # and the internet, and nothing else
      extraCommands = ''
        ${stopRules}
        ip46tables -w -N acestream-out
        ip46tables -w -A acestream-out -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
        iptables -w -A acestream-out -d 127.0.0.53 -p udp --dport 53 -j RETURN
        iptables -w -A acestream-out -d 127.0.0.53 -p tcp --dport 53 -j RETURN
        for proto in tcp udp; do
          ip46tables -w -A acestream-out -o lo -p "$proto" -m multiport --dports ${toString cfg.port},8621,62062,32768:60999 -j RETURN
        done
        ip46tables -w -A acestream-out -o lo -j REJECT
        for net in 10.0.0.0/8 100.64.0.0/10 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4 255.255.255.255/32; do
          iptables -w -A acestream-out -d "$net" -j REJECT
        done
        for net in fc00::/7 fe80::/10 ff00::/8; do
          ip6tables -w -A acestream-out -d "$net" -j REJECT
        done
        ip46tables -w -I OUTPUT -m owner --uid-owner ${toString engineUid} -j acestream-out
      '';
      extraStopCommands = stopRules;
    };
  };
}
