# Security headers for pages and static assets. (The API sets its own on /api responses.)
# `add_header` in a location replaces headers from outer levels, so this file is included in each
# location that serves content.
#
# CSP notes:
#  - style-src allows 'unsafe-inline' because React and Bootstrap set inline style attributes.
#  - media-src allows blob: for recorded-audio playback. Add the recordings storage host here when
#    signed storage URLs are introduced (Phase 4).
#  - connect-src 'self' means the browser may only call our own origin. Provider APIs are called
#    by the backend, never by the browser.
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "DENY" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Permissions-Policy "microphone=(self), camera=(), geolocation=()" always;
# Ignored by browsers on plain HTTP, so it is safe to send from the shared include.
add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
