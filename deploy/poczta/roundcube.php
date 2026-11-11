<?php
// Roundcube as a read-only window into the mail archive (HOM-136). Loaded after the image's
// generated config (mounted as /var/roundcube/config/poczta.php). Opis: docs/poczta.md.

$config['product_name'] = 'Poczta (archiwum)';
$config['language'] = 'pl_PL';

// Dovecot on the internal compose network; plain IMAP never leaves the host.
$config['imap_host'] = 'dovecot:31143';
$config['imap_cache'] = null;
$config['messages_cache'] = false;

// Archive only: no sending, no compose, no deleting or moving (the Maildir is read-only anyway).
$config['smtp_host'] = '';
$config['disabled_actions'] = [
    'mail.compose', 'mail.send', 'mail.reply', 'mail.reply-all', 'mail.forward',
    'mail.delete', 'mail.move', 'mail.import', 'mail.archive',
];
$config['create_default_folders'] = false;
$config['drafts_mbox'] = '';
$config['sent_mbox'] = '';
$config['junk_mbox'] = '';
$config['trash_mbox'] = '';
$config['protect_default_folders'] = false;

// Search: whole message text in every folder of every account by default (Dovecot FTS).
$config['search_scope'] = 'all';
$config['search_mods'] = ['*' => ['subject' => 1, 'from' => 1, 'to' => 1, 'body' => 1]];

// Mail is untrusted input: never load remote images (trackers). HTML mail is shown,
// sanitised by Roundcube, with remote content blocked.
$config['show_images'] = 0;
$config['prefer_html'] = true;

// Login: one user from the Dovecot passwd file; brute-force limit per minute.
$config['login_rate_limit'] = 3;
$config['session_lifetime'] = 60;
$config['ip_check'] = true;
$config['display_product_info'] = 0;
$config['enable_installer'] = false;
