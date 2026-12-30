{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Profiling helpers. Packages are in this category's node.yaml.

# GNU make searches /usr/local/include: `include cuda-prog-rules.mk` works.
cuda_prog_rules:
  file.managed:
    - name: /usr/local/include/cuda-prog-rules.mk
    - source: salt://tree/development/profiler/files/make/cuda-prog-rules.mk
    - user: root
    - group: root
    - mode: '0644'
    - makedirs: True

{% endif %}
