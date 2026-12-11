{% from "map.jinja" import user, home %}
{% from "map.jinja" import os_fam, desktop %}

bootstrap_pkgs:
  pkg.installed: {{ pkgs['essential'] }}

include:
  - edit
  - shell
  - utility
  - gpg
  - devel
{% if desktop != '' %}
  - desktop
{% endif %}

