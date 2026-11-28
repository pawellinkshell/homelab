# secrets
- NEVER write(secret) -> repo; secret = token|api_key|password|private_key|.env content. MAY write names, paths.
- ON homepage_secret(NAME): value = `{{HOMEPAGE_VAR_NAME}}` && edit(@deploy/homepage/.env.example, "HOMEPAGE_VAR_NAME=")
- Owner creates tokens: give cmds with `read -rs` (write to file). NEVER ask_user(secret) in chat.
