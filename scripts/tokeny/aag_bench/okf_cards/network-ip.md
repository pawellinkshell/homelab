# network-ip (192.168.51.0/24)
- ON assign_ip(host):
  => ip = first_free(16..99, @docs/service-addresses.md)
  IF ip in 2..9 || ip in 100..254 => STOP("forbidden range: .2-.9 never, .100-.254 DHCP pool")
  => edit(@docs/service-addresses.md, add ip) && ask_owner(router DHCP reservation; agent has no router access)
