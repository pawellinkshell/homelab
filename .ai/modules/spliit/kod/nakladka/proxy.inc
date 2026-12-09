# Same request as without the overlay: Host stays the address the browser used (server actions
# check it against BASE_URL), forwarded headers from Tailscale Serve are passed on.
proxy_http_version 1.1;
proxy_set_header Host $http_host;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $http_x_forwarded_proto;
proxy_set_header X-Forwarded-Host $http_host;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection $http_connection;
proxy_read_timeout 120s;
client_max_body_size 10m;
