{% from "map.jinja" import user, home, install_pkgs %}
{% from "map.jinja" import os_fam, desktop, is_windows, lists, grain_warnings %}

{{ install_pkgs('bootstrap_pkgs', 'essential') }}

{% if lists['pkg_extra'] %}
{{ install_pkgs('extra_pkgs', 'extra') }}
{% endif %}

{% if grain_warnings %}
grain_warnings:
  test.show_notification:
    - text: {{ ('WARNING: unknown grain values ignored: ' ~ grain_warnings | join(', ')) | json }}
{% endif %}

{# The shell and gpg states are not ported to Windows yet. #}
include:
{% if is_windows %}
  - windows.bootstrap
{% endif %}
  - edit
{% if not is_windows %}
  - shell
{% endif %}
  - utility
{% if not is_windows %}
  - gpg
{% endif %}
  - devel
{% if desktop != '' %}
  - desktop
{% endif %}
