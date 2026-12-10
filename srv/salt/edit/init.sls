{% set editor = grains.get('editor', []) %}
{% set editor = [editor] if editor is string else editor %}

{% if editor %}
include:
{% if 'vim' in editor %}
  - edit.vim
{% endif %}
{% if 'nvim' in editor %}
  - edit.nvim
{% endif %}
{% if 'emacs' in editor %}
  - edit.emacs
{% endif %}
{% endif %}
