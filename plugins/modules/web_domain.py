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
short_description: Manage the settings of a website in ISPConfig
version_added: 0.2.0
description:
  - Changes settings of an existing website (Sites > Websites) through the ISPConfig remote JSON API.
  - Every setting of the tabs Domain, Redirect, SSL, Statistics, Backup and Options of the website form has an option
    of the same name as its field in ISPConfig.
  - A setting that is not given keeps the value stored in ISPConfig.
  - The module does not create, delete or rename websites, and it does not move a website to another server or client
    or choose a directive snippet.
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
  - The remote user needs the functions C(sites_web_domain_get) and C(sites_web_domain_update).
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
  description: ID of the website in ISPConfig.
  returned: success
  type: int
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native, to_text

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec, text)

YES_NO = ('y', 'n')
# The fields of the website form (web_vhost_domain.tform.php) that belong to a website that exists, by tab. Each is an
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


def main():
    spec = argument_spec()
    spec.update(name=dict(type='str', required=True, aliases=['domain']))
    spec.update((name, option(name, kind)) for name, kind in SETTINGS.items())
    module = AnsibleModule(spec, supports_check_mode=True)
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False)
    try:
        site = client.find_website(p['name'])
        result['domain_id'] = int(site['domain_id'])
        if p['apache_directives'] is not None and int(site.get('directive_snippets_id') or 0):
            raise ISPConfigError('Website %s uses a directive snippet, ISPConfig would not write its own Apache directives.'
                                 % site['domain'])

        after = dict((key, stored(key, kind, p[key])) for key, kind in SETTINGS.items() if p[key] is not None)
        # The API does not hand out the statistics password, so a given one always counts as a change.
        before = dict((key, plain(key, site[key])) for key in after if key in site)
        result['changed'] = before != after
        result['diff'] = dict((side, dict((key, value) for key, value in values.items() if key not in SECRETS))
                              for side, values in (('before', before), ('after', after)))

        if result['changed'] and not module.check_mode:
            params = dict((key, site[key]) for key in RESET_WHEN_NOT_SENT)
            params.update(after)
            # An update made for a client would hand the website to that client, so it is always made as administrator.
            client.call('sites_web_domain_update', client_id=0, primary_id=site['domain_id'], params=params)
    except ISPConfigError as exc:
        module.fail_json(msg=to_native(exc))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()
