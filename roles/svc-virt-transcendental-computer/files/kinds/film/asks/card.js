(() => {
  const gl = document.createElement('canvas').getContext('webgl');
  const names = gl && gl.getExtension('WEBGL_debug_renderer_info');
  return names ? gl.getParameter(names.UNMASKED_RENDERER_WEBGL) : 'the processor';
})()
