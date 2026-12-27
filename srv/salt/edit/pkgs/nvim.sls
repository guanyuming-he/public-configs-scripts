{% from 'map.jinja' import user %}

{% set state_id, category = 'edit_nvim_pkgs', 'edit_nvim' %}
{% set unless = 'su -l ' ~ user ~ ' -c \"command -v nvim >/dev/null 2>&1\"' %}
{% include 'package.jinja' %}
