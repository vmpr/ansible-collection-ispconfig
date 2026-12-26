#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: web_domain
short_description: Manage a website in ISPConfig
version_added: 0.2.0
description:
  - Creates, changes or deletes a website (Sites > Websites) through the ISPConfig remote JSON API.
  - Every setting of the tabs Domain, Redirect, SSL, Statistics, Backup and Options of the website form has an option
    of the same name as its field in ISPConfig.
  - A setting that is not given keeps the value stored in ISPConfig, on a new website it gets the default named in
    the notes.
  - A website is only created when O(client_id) is given, so a mistyped name is an error and not a new website.
  - The module does not rename websites, and it does not move a website to another server or client or choose a
    directive snippet.
author:
  - vmpr (@vmpr)
extends_documentation_fragment:
  - vmpr.ispconfig.ispconfig
attributes:
  check_mode:
    description: Can run in C(check_mode) and return changed status prediction without modifying target.
    support: full
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in C(check_mode)), when in diff mode.
    support: full
options:
  name:
    description:
      - Domain of the website.
    type: str
    required: true
    aliases: [domain]
  state:
    description:
      - V(present) creates the website when O(client_id) is given and makes it match the options, V(absent) deletes it.
      - With the website ISPConfig deletes its folder with all files, its Linux user, its logs, its subdomains and
        alias domains, its FTP, shell and WebDAV users, its cron jobs and its protected folders.
      - ISPConfig does not delete the databases of a website. The module refuses to delete a website that still has
        databases, delete those first with M(vmpr.ispconfig.web_database).
    type: str
    choices: [present, absent]
    default: present
    version_added: 0.4.0
  client_id:
    description:
      - ID of the ISPConfig client that owns a new website, V(0) is the administrator.
      - Only used when the website is created. An existing website keeps its owner.
      - Without it a website that does not exist is an error.
    type: int
    version_added: 0.4.0
  server_id:
    description:
      - ID of the ISPConfig server that serves a new website. An existing website is never moved.
    type: int
    default: 1
    version_added: 0.4.0
  delete_backups:
    description:
      - Whether O(state=absent) first deletes the backups ISPConfig made of the website and its databases.
      - ISPConfig can only delete these backups while the website exists. The module refuses to delete a website that
        has backups when this is off.
      - The module orders the deletion, waits until ISPConfig has done it and only then deletes the website.
    type: bool
    default: false
    version_added: 0.4.0
  wait_timeout:
    description:
      - Seconds to wait for ISPConfig to delete the backups. When they are not gone by then the task fails and the
        website stays, a later run carries on.
      - With V(0) the task only orders the deletion of the backups and fails without waiting. A later run deletes the
        website once ISPConfig has deleted them.
    type: int
    default: 180
    version_added: 0.4.0
  ip_address:
    description:
      - IPv4 address of the website, V(*) for every address of the server.
    type: str
    version_added: 0.3.0
  ipv6_address:
    description:
      - IPv6 address of the website, empty for none.
    type: str
    version_added: 0.3.0
  hd_quota:
    description:
      - Disk quota in MB, V(-1) for unlimited.
    type: int
    version_added: 0.3.0
  traffic_quota:
    description:
      - Traffic quota in MB per month, V(-1) for unlimited.
    type: int
    version_added: 0.3.0
  cgi:
    description:
      - Whether CGI is allowed.
    type: bool
    version_added: 0.3.0
  ssi:
    description:
      - Whether server side includes are allowed.
    type: bool
    version_added: 0.3.0
  suexec:
    description:
      - Whether CGI and FastCGI run under the user of the website.
    type: bool
    version_added: 0.3.0
  errordocs:
    description:
      - Whether the website has its own error documents.
    type: bool
    version_added: 0.3.0
  subdomain:
    description:
      - Auto subdomain, the names besides the domain that the website answers for. V(www) adds C(www.) and V(*) every
        name below the domain.
      - With a Let's Encrypt certificate a change makes ISPConfig get a new certificate.
    type: str
    choices: [none, www, '*']
    version_added: 0.3.0
  ssl:
    description:
      - Whether the website has an HTTPS vhost.
    type: bool
  ssl_letsencrypt:
    description:
      - Whether ISPConfig gets the certificate of the website from Let's Encrypt.
      - ISPConfig switches this off again when Let's Encrypt refuses the certificate.
    type: bool
  php:
    description:
      - PHP mode of the website. Quote V(no) in YAML.
    type: str
    choices: ['no', fast-cgi, cgi, mod, suphp, php-fpm, hhvm]
  server_php_id:
    description:
      - ID of the additional PHP version (System > Additional PHP versions), V(0) for the default version.
    type: int
    version_added: 0.3.0
  perl:
    description:
      - Whether Perl is allowed.
    type: bool
    version_added: 0.3.0
  ruby:
    description:
      - Whether Ruby is allowed.
    type: bool
    version_added: 0.3.0
  python:
    description:
      - Whether Python is allowed.
    type: bool
    version_added: 0.3.0
  enable_pagespeed:
    description:
      - Whether PageSpeed is on (nginx).
    type: bool
    version_added: 0.3.0
  active:
    description:
      - Whether ISPConfig serves the website.
    type: bool
  web_folder:
    description:
      - Folder below the document root that the website is served from, empty for the document root.
    type: str
    version_added: 0.3.0
  redirect_type:
    description:
      - Kind of the redirect to O(redirect_path), empty for no redirect. Quote V(no) in YAML.
    type: str
    choices: ['', 'no', R, L, 'R,L', 'R=301,L', last, break, redirect, permanent, proxy]
    version_added: 0.3.0
  redirect_path:
    description:
      - Target of the redirect, a URL or a path below the document root with a slash at both ends.
    type: str
    version_added: 0.3.0
  seo_redirect:
    description:
      - Redirect between the domain and its subdomains, empty for none.
    type: str
    choices: ['', non_www_to_www, www_to_non_www, '*_domain_tld_to_domain_tld', '*_domain_tld_to_www_domain_tld',
              '*_to_domain_tld', '*_to_www_domain_tld']
    version_added: 0.3.0
  rewrite_rules:
    description:
      - Own rewrite rules (nginx).
    type: str
    version_added: 0.3.0
  rewrite_to_https:
    description:
      - Whether the HTTP vhost redirects to HTTPS.
      - With the redirect on, ISPConfig writes O(apache_directives) only into the HTTPS vhost.
    type: bool
  ssl_state:
    description:
      - State in the certificate request.
    type: str
    version_added: 0.3.0
  ssl_locality:
    description:
      - Locality in the certificate request.
    type: str
    version_added: 0.3.0
  ssl_organisation:
    description:
      - Organisation in the certificate request.
    type: str
    version_added: 0.3.0
  ssl_organisation_unit:
    description:
      - Organisation unit in the certificate request.
    type: str
    version_added: 0.3.0
  ssl_country:
    description:
      - Country in the certificate request, two capital letters.
    type: str
    version_added: 0.3.0
  ssl_domain:
    description:
      - Domain of the certificate.
    type: str
    version_added: 0.3.0
  ssl_key:
    description:
      - Private key of an own certificate. ISPConfig only stores it together with O(ssl_action=save).
    type: str
    version_added: 0.3.0
  ssl_request:
    description:
      - Certificate request of an own certificate.
    type: str
    version_added: 0.3.0
  ssl_cert:
    description:
      - Own certificate.
    type: str
    version_added: 0.3.0
  ssl_bundle:
    description:
      - Certificate chain of an own certificate.
    type: str
    version_added: 0.3.0
  ssl_action:
    description:
      - What ISPConfig does with the own certificate, V(save), V(create) or V(del).
      - This is an order, not a state. ISPConfig empties the field once it is done, so the task reports a change on
        every run that gives an action.
    type: str
    choices: ['', save, create, del]
    version_added: 0.3.0
  stats_password:
    description:
      - Password of the web statistics.
      - The API does not hand out the stored password, so a given password is written and reported as a change on
        every run.
    type: str
    version_added: 0.3.0
  stats_type:
    description:
      - Program for the web statistics, empty for none.
    type: str
    choices: [awstats, goaccess, webalizer, '']
    version_added: 0.3.0
  backup_interval:
    description:
      - How often ISPConfig backs up the website.
    type: str
    choices: [none, daily, weekly, monthly]
    version_added: 0.3.0
  backup_copies:
    description:
      - Number of backups ISPConfig keeps.
    type: int
    choices: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 30]
    version_added: 0.3.0
  backup_excludes:
    description:
      - Folders the backup leaves out, separated by commas.
    type: str
    version_added: 0.3.0
  backup_format_web:
    description:
      - Archive format of the backup of the files.
    type: str
    choices: [default, zip, zip_bzip2, tar_gzip, tar_bzip2, tar_xz, tar_7z_lzma2, tar_7z_lzma, tar_7z_ppmd, tar_7z_bzip2]
    version_added: 0.3.0
  backup_format_db:
    description:
      - Archive format of the backup of the databases.
    type: str
    choices: [zip, zip_bzip2, gzip, bzip2, xz, 7z_lzma2, 7z_lzma, 7z_ppmd, 7z_bzip2]
    version_added: 0.3.0
  backup_encrypt:
    description:
      - Whether the backups are encrypted with O(backup_password).
    type: bool
    version_added: 0.3.0
  backup_password:
    description:
      - Password of the encrypted backups.
    type: str
    version_added: 0.3.0
  system_user:
    description:
      - Linux user of the website.
    type: str
    version_added: 0.3.0
  system_group:
    description:
      - Linux group of the website.
    type: str
    version_added: 0.3.0
  allow_override:
    description:
      - Apache C(AllowOverride) of the document root.
    type: str
    version_added: 0.3.0
  php_fpm_use_socket:
    description:
      - Whether PHP-FPM listens on a socket instead of a TCP port.
    type: bool
    version_added: 0.3.0
  php_fpm_chroot:
    description:
      - Whether PHP-FPM runs in a chroot.
    type: bool
    version_added: 0.3.0
  pm:
    description:
      - Process manager of PHP-FPM.
    type: str
    choices: [static, dynamic, ondemand]
    version_added: 0.3.0
  pm_max_children:
    description:
      - PHP-FPM C(pm.max_children).
    type: int
    version_added: 0.3.0
  pm_start_servers:
    description:
      - PHP-FPM C(pm.start_servers).
    type: int
    version_added: 0.3.0
  pm_min_spare_servers:
    description:
      - PHP-FPM C(pm.min_spare_servers).
    type: int
    version_added: 0.3.0
  pm_max_spare_servers:
    description:
      - PHP-FPM C(pm.max_spare_servers).
    type: int
    version_added: 0.3.0
  pm_process_idle_timeout:
    description:
      - PHP-FPM C(pm.process_idle_timeout) in seconds.
    type: int
    version_added: 0.3.0
  pm_max_requests:
    description:
      - PHP-FPM C(pm.max_requests).
    type: int
    version_added: 0.3.0
  php_open_basedir:
    description:
      - PHP C(open_basedir), paths separated by colons.
    type: str
    version_added: 0.3.0
  custom_php_ini:
    description:
      - Own php.ini settings of the website. The text replaces the stored one.
    type: str
    version_added: 0.3.0
  apache_directives:
    description:
      - Own Apache directives of the website. The text replaces the stored one.
      - ISPConfig refuses directives named in its C(security/apache_directives.blacklist).
      - A website that uses a directive snippet is refused, ISPConfig writes the snippet in place of this text.
    type: str
  nginx_directives:
    description:
      - Own nginx directives of the website. The text replaces the stored one.
    type: str
    version_added: 0.3.0
  proxy_directives:
    description:
      - Own directives of the reverse proxy (nginx). The text replaces the stored one.
    type: str
    version_added: 0.3.0
  added_date:
    description:
      - Day the website was added, as C(YYYY-MM-DD).
    type: str
    version_added: 0.3.0
  added_by:
    description:
      - Name of who added the website.
    type: str
    version_added: 0.3.0
  http_port:
    description:
      - Port of the HTTP vhost.
    type: int
    version_added: 0.3.0
  https_port:
    description:
      - Port of the HTTPS vhost.
    type: int
    version_added: 0.3.0
  log_retention:
    description:
      - Days ISPConfig keeps the access logs of the website.
    type: int
  proxy_protocol:
    description:
      - Whether the website expects the PROXY protocol.
    type: bool
    version_added: 0.3.0
  jailkit_chroot_app_sections:
    description:
      - Jailkit sections of the chroot of the website, separated by spaces.
    type: str
    version_added: 0.3.0
  jailkit_chroot_app_programs:
    description:
      - Programs in the chroot of the website, separated by spaces.
    type: str
    version_added: 0.3.0
  delete_unused_jailkit:
    description:
      - Whether ISPConfig deletes a chroot that is no longer used.
    type: bool
    version_added: 0.3.0
  disable_symlinknotowner:
    description:
      - Whether Apache follows symbolic links to files of another owner.
    type: bool
    version_added: 0.3.0
notes:
  - The remote user needs the functions C(sites_web_domain_get) and C(sites_web_domain_update), to create a website
    C(sites_web_domain_add), and to delete one C(sites_web_domain_delete), C(sites_web_domain_backup) and
    C(sites_database_get).
  - A new website gets the default of the website form for every setting that is not given, with these exceptions.
    O(ip_address) is V(*), the ports are V(80) and V(443), O(backup_interval) is V(none) with V(1) copy,
    O(proxy_protocol) is off and O(php) is V(no). O(added_date) is the day of the run and O(added_by) the remote user.
  - ISPConfig refuses a PHP mode that its system configuration does not allow (System > Interface Config > Sites).
    Check mode does not ask ISPConfig, so it can not tell.
  - A new website with O(ssl=true) and O(ssl_letsencrypt=true) is stored without both first and gets them with an
    update right after, like in the panel. ISPConfig can only request a certificate for a website that exists.
  - ISPConfig stores its own values for O(system_user), O(system_group), O(allow_override) and O(php_open_basedir)
    in a new website. Where one of them is given and differs, the same update sets it.
  - ISPConfig creates and deletes the folder, the Linux user and the vhost of a website a little later (usually within
    a minute) and does not report back when that fails.
  - A deleted website can not be brought back, ISPConfig removes its folder with all files.
  - In check mode nothing is deleted, so a website whose databases an earlier task would delete still has them. The
    module then reports the change with a warning instead of failing.
  - In a text, line endings, white space at the end of a line and white space around the text do not count as a
    difference.
  - The secret settings O(ssl_key), O(stats_password) and O(backup_password) are left out of the diff. They are sent and
    compared character by character, white space at their ends included.
'''

EXAMPLES = r'''
- name: Website that hands every request to a backend
  vmpr.ispconfig.web_domain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: app.example.com
    ssl: true
    ssl_letsencrypt: true
    rewrite_to_https: true
    php: 'no'
    apache_directives: |
      ProxyPass / http://192.0.2.10:3000/
      ProxyPassReverse / http://192.0.2.10:3000/

- name: New website of client 3, created when it does not exist
  vmpr.ispconfig.web_domain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: shop.example.com
    client_id: 3
    php: php-fpm
    ssl: true
    ssl_letsencrypt: true

- name: Website that is no longer used, with the backups ISPConfig made of it
  vmpr.ispconfig.web_domain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: old.example.com
    state: absent
    delete_backups: true

- name: Website that also answers for www and sends it to the plain domain
  vmpr.ispconfig.web_domain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: example.com
    subdomain: www
    seo_redirect: www_to_non_www
    rewrite_to_https: true
    backup_interval: daily
    backup_copies: 7
'''

RETURN = r'''
domain_id:
  description: ID of the website in ISPConfig. After a deletion the ID it had.
  returned: when the website exists or was deleted
  type: int
'''

import time

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native, to_text

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec, number, text)

YES_NO = ('y', 'n')
# The fields of the website form (web_vhost_domain.tform.php) that are settings of a website, by tab. Each is an
# option of the same name. A tuple is a checkbox with the values stored for on and off, a list holds the choices.
SETTINGS = dict(
    # Domain
    ip_address='str', ipv6_address='str', hd_quota='int', traffic_quota='int', cgi=YES_NO, ssi=YES_NO, suexec=YES_NO,
    errordocs=('1', '0'), subdomain=['none', 'www', '*'], ssl=YES_NO, ssl_letsencrypt=YES_NO,
    php=['no', 'fast-cgi', 'cgi', 'mod', 'suphp', 'php-fpm', 'hhvm'], server_php_id='int', perl=YES_NO, ruby=YES_NO,
    python=YES_NO, enable_pagespeed=YES_NO, active=YES_NO, web_folder='str',
    # Redirect
    redirect_type=['', 'no', 'R', 'L', 'R,L', 'R=301,L', 'last', 'break', 'redirect', 'permanent', 'proxy'],
    redirect_path='str',
    seo_redirect=['', 'non_www_to_www', 'www_to_non_www', '*_domain_tld_to_domain_tld', '*_domain_tld_to_www_domain_tld',
                  '*_to_domain_tld', '*_to_www_domain_tld'],
    rewrite_rules='str', rewrite_to_https=YES_NO,
    # SSL
    ssl_state='str', ssl_locality='str', ssl_organisation='str', ssl_organisation_unit='str', ssl_country='str',
    ssl_domain='str', ssl_key='str', ssl_request='str', ssl_cert='str', ssl_bundle='str',
    ssl_action=['', 'save', 'create', 'del'],
    # Statistics
    stats_password='str', stats_type=['awstats', 'goaccess', 'webalizer', ''],
    # Backup
    backup_interval=['none', 'daily', 'weekly', 'monthly'], backup_copies=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 30],
    backup_excludes='str',
    backup_format_web=['default', 'zip', 'zip_bzip2', 'tar_gzip', 'tar_bzip2', 'tar_xz', 'tar_7z_lzma2', 'tar_7z_lzma',
                       'tar_7z_ppmd', 'tar_7z_bzip2'],
    backup_format_db=['zip', 'zip_bzip2', 'gzip', 'bzip2', 'xz', '7z_lzma2', '7z_lzma', '7z_ppmd', '7z_bzip2'],
    backup_encrypt=YES_NO, backup_password='str',
    # Options
    system_user='str', system_group='str', allow_override='str', php_fpm_use_socket=YES_NO, php_fpm_chroot=YES_NO,
    pm=['static', 'dynamic', 'ondemand'], pm_max_children='int', pm_start_servers='int', pm_min_spare_servers='int',
    pm_max_spare_servers='int', pm_process_idle_timeout='int', pm_max_requests='int', php_open_basedir='str',
    custom_php_ini='str', apache_directives='str', nginx_directives='str', proxy_directives='str', added_date='str',
    added_by='str', http_port='int', https_port='int', log_retention='int', proxy_protocol=YES_NO,
    jailkit_chroot_app_sections='str', jailkit_chroot_app_programs='str', delete_unused_jailkit=YES_NO,
    disable_symlinknotowner=YES_NO,
)
SECRETS = ('ssl_key', 'stats_password', 'backup_password')
# ISPConfig puts its own defaults in place of these fields when an update does not send them.
RESET_WHEN_NOT_SENT = ('log_retention', 'pm_max_children', 'pm_start_servers', 'pm_min_spare_servers', 'pm_max_spare_servers')
# What a new website gets for a setting that is not given. The API fills in nothing by itself, so every setting is
# sent. It is the default of the website form, and where the API refuses that one as no valid choice (address, ports,
# backup) the default of the database column. proxy_protocol is off, as the panel stores it for a new website. PHP is
# off: the default of the form is refused by a server that does not allow that mode, and check mode can not see that.
CREATE_DEFAULTS = dict(
    # Domain
    ip_address='*', ipv6_address='', hd_quota=-1, traffic_quota=-1, cgi=False, ssi=False, suexec=True, errordocs=False,
    subdomain='www', ssl=False, ssl_letsencrypt=False, php='no', server_php_id=0, perl=False, ruby=False,
    python=False, enable_pagespeed=False, active=True, web_folder='',
    # Redirect
    redirect_type='', redirect_path='', seo_redirect='', rewrite_rules='', rewrite_to_https=False,
    # SSL
    ssl_state='', ssl_locality='', ssl_organisation='', ssl_organisation_unit='', ssl_domain='', ssl_request='',
    ssl_cert='', ssl_bundle='', ssl_action='',
    # Statistics
    stats_type='awstats',
    # Backup
    backup_interval='none', backup_copies=1, backup_excludes='', backup_format_web='default', backup_format_db='gzip',
    backup_encrypt=False,
    # Options
    allow_override='All', php_fpm_use_socket=True, php_fpm_chroot=False, pm='ondemand', pm_max_children=10,
    pm_start_servers=2, pm_min_spare_servers=1, pm_max_spare_servers=5, pm_process_idle_timeout=10, pm_max_requests=0,
    custom_php_ini='', apache_directives='', nginx_directives='', proxy_directives='', http_port=80, https_port=443,
    log_retention=30, proxy_protocol=False, jailkit_chroot_app_sections='', jailkit_chroot_app_programs='',
    delete_unused_jailkit=False, disable_symlinknotowner=False,
)
# Settings a new website is stored without when they are not given: no secret is made up, ISPConfig derives the Linux
# user, the group and open_basedir, an empty country is no choice of the form, and the module fills in day and name.
NO_CREATE_DEFAULT = SECRETS + ('ssl_country', 'system_user', 'system_group', 'php_open_basedir', 'added_date', 'added_by')
# Seconds between two looks whether ISPConfig has deleted the backups.
POLL = 5


def option(name, kind):
    if isinstance(kind, tuple):
        return dict(type='bool')
    if isinstance(kind, list):
        return dict(type='int' if isinstance(kind[0], int) else 'str', choices=kind)
    return dict(type=kind, no_log=name in SECRETS)


def plain(name, value):
    """A key or a password counts character by character, any other text without the differences text() ignores."""
    return to_text('' if value is None else value) if name in SECRETS else text(value)


def stored(name, kind, value):
    """The value of an option the way ISPConfig stores it."""
    if isinstance(kind, tuple):
        return kind[0] if value else kind[1]
    return plain(name, value)


def shown(values):
    return dict((key, value) for key, value in values.items() if key not in SECRETS)


def update(module, client, site, result):
    p = module.params
    if p['apache_directives'] is not None and int(site.get('directive_snippets_id') or 0):
        raise ISPConfigError('Website %s uses a directive snippet, ISPConfig would not write its own Apache directives.'
                             % site['domain'])

    after = dict((key, stored(key, kind, p[key])) for key, kind in SETTINGS.items() if p[key] is not None)
    # The API does not hand out the statistics password, so a given one always counts as a change.
    before = dict((key, plain(key, site[key])) for key in after if key in site)
    result['changed'] = before != after
    result['diff'] = dict(before=shown(before), after=shown(after))

    if result['changed'] and not module.check_mode:
        params = dict((key, site[key]) for key in RESET_WHEN_NOT_SENT)
        params.update(after)
        # An update made for a client would hand the website to that client, so it is always made as administrator.
        client.call('sites_web_domain_update', client_id=0, primary_id=site['domain_id'], params=params)
        result['written'] = True


def create(module, client, domain, result):
    p = module.params
    if p['client_id'] is None:
        raise ISPConfigError('ISPConfig has no website named %s. It is only created when client_id is given.' % domain)

    params = dict((key, stored(key, SETTINGS[key], value)) for key, value in CREATE_DEFAULTS.items())
    params.update((key, stored(key, kind, p[key])) for key, kind in SETTINGS.items() if p[key] is not None)
    params.setdefault('added_date', time.strftime('%Y-%m-%d'))
    params.setdefault('added_by', p['api_username'])
    # The API takes these as given: without a type the record would be no website.
    params.update(domain=domain, type='vhost', parent_domain_id='0', vhost_type='name', server_id=text(p['server_id']))
    result['changed'] = True
    result['diff'] = dict(before={}, after=shown(params))
    if module.check_mode:
        return

    given = dict((key, params[key]) for key, kind in SETTINGS.items() if p[key] is not None and key not in SECRETS)
    if params['ssl'] == 'y' and params['ssl_letsencrypt'] == 'y':
        # ISPConfig can only request a certificate for a website that exists, so the website is stored without.
        params = dict(params, ssl='n', ssl_letsencrypt='n')
    answer = client.call('sites_web_domain_add', client_id=p['client_id'], params=params)
    if number(answer) < 1:
        raise ISPConfigError('sites_web_domain_add: ISPConfig answered %s and no ID, look whether website %s is stored.'
                             % (to_native(answer), domain))
    result['domain_id'] = number(answer)
    result['written'] = True
    # ISPConfig puts its own values into some settings of a new website (allow_override, open_basedir, Linux user and
    # group), and both certificate switches were held back. What is given and stored differently follows with an
    # update, with the fields that an update would reset when they are not sent.
    site = client.find_website(domain)
    later = dict((key, value) for key, value in given.items() if key in site and plain(key, site[key]) != value)
    if later:
        params = dict((key, site[key]) for key in RESET_WHEN_NOT_SENT)
        params.update(later)
        # An update made for a client would hand the website to that client, so it is always made as administrator.
        client.call('sites_web_domain_update', client_id=0, primary_id=result['domain_id'], params=params)


def backups_of(client, site):
    return client.rows('sites_web_domain_backup_list', dict(parent_domain_id=site['domain_id']), ('backup_id',),
                       site_id=site['domain_id'])


def databases_of(client, site):
    return sorted(to_native(row['database_name']) for row in
                  client.rows('sites_database_get', dict(parent_domain_id=site['domain_id']), ('database_name',)))


def delete(module, client, site, result):
    p = module.params
    databases = databases_of(client, site)
    backups = backups_of(client, site)
    result['changed'] = True
    result['diff'] = dict(before=dict(domain=site['domain'], backups=len(backups)), after={})
    if backups and not p['delete_backups']:
        raise ISPConfigError('Website %s has %d backups in ISPConfig, which can only delete them while the website exists. '
                             'Set delete_backups to delete them with it.' % (site['domain'], len(backups)))
    if databases:
        # ISPConfig would leave the databases without a website and take rights from their users.
        message = ('Website %s still has the databases %s, delete them first.' % (site['domain'], ', '.join(databases)))
        if not module.check_mode:
            raise ISPConfigError(message)
        module.warn(message + ' Nothing is deleted in check mode, a real run only deletes the website once they are gone.')
    if module.check_mode:
        return

    end = time.time() + p['wait_timeout']
    ordered = set(to_text(backup['backup_id']) for backup in backups)
    for backup in backups:
        try:
            taken = client.call('sites_web_domain_backup', primary_id=backup['backup_id'], action_type='backup_delete')
        except ISPConfigError as exc:
            # An earlier run has ordered this deletion and ISPConfig has not done it yet.
            if 'already a pending backup_delete' not in to_native(exc):
                raise
            continue
        if taken is not True:
            raise ISPConfigError('sites_web_domain_backup: ISPConfig did not take the order to delete backup %s of website '
                                 '%s, so the website is not deleted.' % (backup['backup_id'], site['domain']))
        result['written'] = True
    left = len(backups)
    while left:
        there = set(to_text(backup['backup_id']) for backup in backups_of(client, site))
        left = len(there)
        if there - ordered:
            raise ISPConfigError('Website %s got the new backups %s while the others were deleted, so the website is not '
                                 'deleted. A later run of this task carries on.'
                                 % (site['domain'], ', '.join(sorted(there - ordered))))
        if left and time.time() >= end:
            raise ISPConfigError('%d of %d backups of website %s are still there after %d seconds, so the website is not '
                                 'deleted. ISPConfig deletes them in a server run, a later run of this task carries on.'
                                 % (left, len(backups), site['domain'], p['wait_timeout']))
        if left:
            time.sleep(POLL)
    if backups:
        # The wait took its time: a database that came to the website meanwhile would lose it.
        databases = databases_of(client, site)
        if databases:
            raise ISPConfigError('Website %s still has the databases %s, delete them first.' % (site['domain'], ', '.join(databases)))
    client.delete('sites_web_domain_delete', site['domain_id'])
    result['written'] = True


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['domain']),
        state=dict(type='str', choices=['present', 'absent'], default='present'),
        client_id=dict(type='int'),
        server_id=dict(type='int', default=1),
        delete_backups=dict(type='bool', default=False),
        wait_timeout=dict(type='int', default=180),
    )
    spec.update((name, option(name, kind)) for name, kind in SETTINGS.items())
    module = AnsibleModule(spec, supports_check_mode=True)
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False)
    try:
        site = client.find_website(p['name'], required=False)
        if site:
            result['domain_id'] = int(site['domain_id'])
        if p['state'] == 'absent':
            if site:
                delete(module, client, site, result)
        elif site:
            update(module, client, site, result)
        else:
            create(module, client, p['name'].lower().rstrip('.'), result)
    except ISPConfigError as exc:
        # What the API has stored or ordered stays, also when a call after it fails.
        failure = dict(msg=to_native(exc), changed=result.get('written', False))
        if 'domain_id' in result:
            failure['domain_id'] = result['domain_id']
        module.fail_json(**failure)
    finally:
        client.logout()
    result.pop('written', None)
    module.exit_json(**result)


if __name__ == '__main__':
    main()
