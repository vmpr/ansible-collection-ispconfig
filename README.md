# vmpr.ispconfig

Ansible modules that manage [ISPConfig](https://www.ispconfig.org/) objects through the ISPConfig remote JSON API
(`remote/json.php`). The modules need nothing but Ansible itself.

| Module | What it does |
|---|---|
| `vmpr.ispconfig.dns_zone` | Creates, changes or deletes a primary DNS zone |
| `vmpr.ispconfig.dns_record` | Makes the `A` or `NS` records of one name match a list of values |
| `vmpr.ispconfig.web_domain` | Creates, changes or deletes a website: every field of the website form |
| `vmpr.ispconfig.web_aliasdomain` | Creates, changes or deletes an alias domain of a website |
| `vmpr.ispconfig.web_database` | Deletes a database of a website |
| `vmpr.ispconfig.web_database_user` | Deletes a database user |

All modules support check mode and diff mode. Written against ISPConfig 3.3. Needs ansible-core 2.15 or newer and
no extra Python libraries.

## Installation

```
ansible-galaxy collection install vmpr.ispconfig
```

## ISPConfig side

1. Allow the remote API: `remote_api_allowed=yes` in `/usr/local/ispconfig/security/security_settings.ini`.
2. Add a remote user under System > Remote Users with the functions of what you manage: the DNS zone functions and
   those of the record types, the web domain functions for websites, the alias domain functions for alias domains,
   the database and database user functions for those.
   Limit it to the addresses your Ansible runs come from.

## Example

```yaml
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/vmpr.ispconfig.ispconfig:
      api_url: https://panel.example.com:8080/remote/json.php
      api_username: ansible
      api_password: "{{ ispconfig_remote_password }}"
  tasks:
    - name: Zone for one host name
      vmpr.ispconfig.dns_zone:
        name: app.example.com
        ns: ns1.example.com
        mbox: hostmaster.example.com

    - name: Name server of the zone
      vmpr.ispconfig.dns_record:
        zone: app.example.com
        name: app.example.com
        type: NS
        values: [ns1.example.com]

    - name: Address of the zone apex
      vmpr.ispconfig.dns_record:
        zone: app.example.com
        name: app.example.com
        type: A
        values: [192.0.2.10]
```

## Good to know

- ISPConfig stores a change at once and writes it to the name server a little later (usually within a minute).
- ISPConfig signs new zones by default (DNSSEC). `dns_zone` only does that with `dnssec: true`.
- `dns_record` owns all records of the given name and type: values that are not listed are deleted.
- Give internationalised domain names in their ASCII form (punycode, `xn--...`).
- `web_domain` only creates a website when `client_id` is given, so a mistyped name is an error and not a new
  website. A setting that is not given stays, on a new website it gets the default of the website form.
- `web_domain` with `state: absent` deletes a website with its folder and all files. ISPConfig keeps the databases
  of a deleted website, so the module refuses while the website has any: delete the database, then its user, then the
  website. `delete_backups: true` deletes the backups ISPConfig made, which it can only do while the website exists.
- `web_database` and `web_database_user` only delete for now.
- `web_domain` has one option per field of the tabs Domain, Redirect, SSL, Statistics, Backup and Options. Not offered:
  the domain itself, the server, the client and the directive snippet.
- A change of the auto subdomain or a new alias domain makes ISPConfig get a new Let's Encrypt certificate. When
  Let's Encrypt refuses it, ISPConfig switches Let's Encrypt off for the website and the next run reports that.
- With the redirect to HTTPS on, ISPConfig writes the own Apache directives of a website only into its HTTPS vhost.

## Releasing

Set the new version in `galaxy.yml`, add its section to `CHANGELOG.md`, commit, then push the tag `v<version>`. The CI
run of the tag tests the collection, uploads it to Ansible Galaxy and creates the GitHub release from the same file.

## Licence

GPL-3.0-or-later, see [LICENSE](LICENSE).
