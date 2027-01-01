# Caddy, as it comes, but for a user who is not root. The copy of the program has no extra rights of its own: with them it would not start in a container that has given all away.
FROM caddy:2-alpine
RUN cp /usr/bin/caddy /tmp/caddy && mv /tmp/caddy /usr/bin/caddy \
 && addgroup -g 10002 front && adduser -D -H -u 10002 -G front front && mkdir -p /pages && chown -R 10002:10002 /data /config
USER 10002:10002
