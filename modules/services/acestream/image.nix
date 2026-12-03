{
  # Version + digest, so a reinstall pulls exactly this engine. From Docker Hub, not ghcr.io:
  # the route to GitHub loses packets here and pulls time out (same image, same digest)
  image = "docker.io/martinbjeldbak/acestream-http-proxy:3.5.1@sha256:2679f0473013d1b73ca56c77866ab77f4fd8874012d3f7c36b43c5adf6a8bdca";
}
