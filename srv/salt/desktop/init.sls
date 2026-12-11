# Desktop and their apps

{% from 'map.jinja' import desktop %}

{% set desktop_apps = grains.get('desktop_apps', []) %}

include:
  - desktop.basic_apps
  - desktop.configurator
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

