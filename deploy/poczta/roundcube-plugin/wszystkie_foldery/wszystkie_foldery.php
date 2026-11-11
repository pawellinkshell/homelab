<?php
/**
 * Show every IMAP folder, not only subscribed ones (HOM-136).
 *
 * The archive gets its folders from mbsync, so nobody subscribes to them, and Roundcube lists
 * only subscribed folders. This plugin answers the "subscribed folders" query (LSUB) with the
 * full folder list (LIST), so new folders of every account appear without any manual step.
 */
class wszystkie_foldery extends rcube_plugin
{
    private $busy = false;

    public function init()
    {
        $this->add_hook('storage_folders', [$this, 'storage_folders']);
    }

    public function storage_folders($args)
    {
        if ($args['mode'] !== 'LSUB' || $this->busy) {
            return $args;
        }
        $this->busy = true;
        $args['folders'] = rcube::get_instance()->get_storage()
            ->list_folders($args['root'], $args['name'], $args['filter'], null, true);
        $this->busy = false;
        return $args;
    }
}
