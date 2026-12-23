# Profiling helpers. Packages are in devel/categories/profile.sls.

# GNU make searches /usr/local/include: `include cuda-prog-rules.mk` works.
cuda_prog_rules:
  file.managed:
    - name: /usr/local/include/cuda-prog-rules.mk
    - source: salt://devel/files/make/cuda-prog-rules.mk
    - user: root
    - group: root
    - mode: '0644'
    - makedirs: True
