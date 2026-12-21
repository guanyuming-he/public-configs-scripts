{% from 'map.jinja' import is_windows, desktop, lists %}

include:
  - packages.essential
{% if lists['packages.extra'] %}
  - packages.extra
{% endif %}
  - devel.packages.git
{% if not is_windows %}
  - shell.packages.bash
  - gpg.packages.gpg
{% endif %}
{% if desktop != '' %}
  - desktop.packages.basic
{% if desktop == 'kde' %}
  - desktop.packages.kde
{% elif desktop == 'xfce' %}
  - desktop.packages.xfce
{% endif %}
{% endif %}
