# Desktop and their apps

{% from 'map.jinja' import desktop, is_windows %}

{% set desktop_apps = grains.get('desktop_apps', []) %}

include:
  - desktop.basic_apps
{% if not is_windows %}
  - desktop.configurator
{% endif %}
{% if 'document' in desktop_apps %}
  - desktop.document_apps
{% endif %}
{% if 'graphics' in desktop_apps %}
  - desktop.graphics_apps
{% endif %}

{% if desktop == 'xfce' %}
  - desktop.xfce
{% elif desktop == 'kde' %}
  - desktop.kde
#{% elif desktop == 'mate' %}
#  - desktop.mate
#{% elif desktop == 'gnome' %}
#  - desktop.gnome
{% endif %}

