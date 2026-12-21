    signal.signal(signal.SIGHUP, lambda *_: (cfg.reload_if_changed(), easy_apply(cfg)))
