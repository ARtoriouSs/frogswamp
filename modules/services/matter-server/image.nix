{
  # Version + digest, so a reinstall pulls exactly this server. matterjs-server replaces python-matter-server
  # (same WebSocket API for HA; the python image stopped at 8.1.0)
  image = "ghcr.io/matter-js/matterjs-server:1.5.5@sha256:ee149c7c67eff0e90f131e8f0d628f7b099591ec58473c8cda1209e8ae4df66e";
}
