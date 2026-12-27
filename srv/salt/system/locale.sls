{% from 'map.jinja' import is_windows %}

{% set locale = salt['grains.get']('system.locale', '', delimiter='.') %}

{% if is_windows %}
system_locale_unsupported:
  test.show_notification:
    - text: 'WARNING: system.locale is not supported on Windows, skipped'
{% else %}
include:
  - packages.essential

locale_generated:
  locale.present:
    - name: {{ locale | json }}
    - require:
      - sls: packages.essential

# update-locale, not localectl: Debian 13 no longer supports the latter.
system_locale:
  cmd.run:
    - name: {{ ('update-locale LANG=' ~ locale) | json }}
    - unless: {{ ('grep -qxE \'LANG="?' ~ locale | replace('.', '\\.') ~ '"?\' /etc/default/locale') | json }}
    - require:
      - locale: locale_generated
{% endif %}
