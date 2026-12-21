{% from 'map.jinja' import is_windows, desktop, lists %}

include:
  - packages.essential
{% if lists['packages.extra'] %}
  - packages.extra
{% endif %}
  - devel.pkgs.git
{% if not is_windows %}
  - shell.pkgs.bash
  - utility.gpg.pkgs
{% endif %}
{% if desktop != '' %}
  - desktop.pkgs.basic
{% if desktop == 'kde' %}
  - desktop.pkgs.kde
{% elif desktop == 'xfce' %}
  - desktop.pkgs.xfce
{% endif %}
{% endif %}
