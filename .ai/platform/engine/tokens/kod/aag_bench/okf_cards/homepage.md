# homepage
- ON add_app(name) || add_ct(id):
  => edit(@deploy/homepage/config/services.yaml, tile{href, description, proxmoxNode: pve, proxmoxVMID: id})
  IF ct => edit(@deploy/homepage/hoststats.py, LXC_TILES[id])
- Secrets: `{{HOMEPAGE_VAR_NAME}}`, see @.ai/okf/secrets.md
