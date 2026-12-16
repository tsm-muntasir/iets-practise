# Included by both server templates. Not an envsubst template itself (no .template suffix),
# so Nginx variables like $host are left alone.

location = /nginx-health {
    access_log off;
    default_type text/plain;
    return 200 "ok\n";
}

# Readiness for uptime monitors. It reports only ok/degraded per dependency, no versions or hosts.
location ~ ^/health/(live|ready)$ {
    access_log off;
    proxy_pass http://api:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    proxy_connect_timeout 3s;
    proxy_read_timeout 5s;
}

# API. 1 MB is enough for JSON. The audio upload route below has its own, larger limit.
location /api/ {
    client_max_body_size 1m;
    proxy_pass http://api:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    # $proxy_add_x_forwarded_for appends the real peer address as the LAST entry. The API is
    # configured with TRUSTED_PROXY_COUNT=1 and reads that entry, so a client-supplied
    # X-Forwarded-For cannot spoof its address.
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Request-ID $request_id;
    proxy_set_header Connection "";
    proxy_read_timeout 60s;
    proxy_connect_timeout 5s;
}

# One answer's recording. The API enforces MAX_AUDIO_BYTES (25 000 000 by default), and this limit sits just above it.
# A regular expression location is chosen over the /api/ prefix above, so this route alone accepts large bodies.
location ~ ^/api/v1/ielts/tests/[0-9a-fA-F-]+/turns/[0-9]+/audio$ {
    client_max_body_size 26m;
    proxy_pass http://api:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Request-ID $request_id;
    proxy_set_header Connection "";
    proxy_read_timeout 90s;
    proxy_connect_timeout 5s;
}

# Credential endpoints get a stricter request rate on top of the application's own limits.
location /api/v1/auth/ {
    limit_req zone=auth burst=20 nodelay;
    limit_req_status 429;
    client_max_body_size 64k;
    proxy_pass http://api:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Request-ID $request_id;
    proxy_set_header Connection "";
}

# Interactive API docs are disabled in staging and production by the app. Block them here too.
location ~ ^/api/(docs|openapi\.json)$ {
    return 404;
}

# Hashed build assets can be cached for a long time.
location /assets/ {
    root /usr/share/nginx/html;
    expires 1y;
    add_header Cache-Control "public, immutable";
    include /etc/nginx/templates-src/security-headers.inc;
    access_log off;
}

# Single-page app: any other path serves index.html and React Router takes over.
location / {
    root /usr/share/nginx/html;
    try_files $uri /index.html;
    add_header Cache-Control "no-cache";
    include /etc/nginx/templates-src/security-headers.inc;
}
