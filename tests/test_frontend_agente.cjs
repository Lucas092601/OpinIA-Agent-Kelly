// Pruebas del panel OpinIA Agent con Vue y fetch simulados (no sustituyen la prueba en navegador).
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
let app;
let opciones;
let response;
const requests = [];
const contexto = {
  Vue: {ref: value => ({value}), computed: fn => ({get value() {return fn();}}),
        createApp: o => ({mount() {opciones = o; app = o.setup();}})},
  fetch: async (url, options) => {requests.push({url, options}); if (typeof response !== 'function') throw response; return response(url, options);}
};
vm.runInNewContext(script, contexto);
// Error de red creado en el mismo contexto que el script, como hace fetch en el navegador.
const errorDeRed = vm.runInContext('new TypeError("Failed to fetch")', contexto);

const traza = (extra = {}) => ({id_ejecucion: 'abc123', modalidad: 'real', proveedor: 'openai', modelo: 'gpt-5.4-mini',
  ruta: 'atencion_cliente', herramienta_solicitada: 'predecir_sentimiento', herramienta_ejecutada: 'predecir_sentimiento',
  estado_herramienta: 'exitosa', llamadas_llm: 2, herramientas_ejecutadas: 1, limite_llamadas_llm: 2,
  limite_herramientas: 1, duracion_ms: 900, errores: [], ...extra});
const respuestaAgente = (extra = {}) => ({id_ejecucion: 'abc123', estado: 'completado', ruta: 'atencion_cliente',
  mensaje: 'El cliente recibió un producto roto.', prediccion: {sentimiento: 'negativo',
  probabilidades: {negativo: 0.39, neutro: 0.32, positivo: 0.29}, confianza_baja: true, umbral_confianza: 0.5,
  prioridad_sugerida: 'media'}, metricas: null, respuesta_sugerida: 'Lamentamos lo ocurrido.',
  acciones_recomendadas: ['Revisar pedido'], aspectos_clave: [], pregunta_aclaracion: null, traza: traza(), ...extra});
const ok = datos => () => ({ok: true, status: 200, json: async () => datos});

(async () => {
  // El estado se consulta al montar, sin exponer secretos.
  assert.equal(typeof opciones.mounted, 'function');
  response = ok({llm_configurado: true, modelo: 'gpt-5.4-mini', modelo_original_disponible: true});
  await app.consultarEstadoAgente();
  assert.equal(app.estadoAgente.value.modelo, 'gpt-5.4-mini');
  response = new Error('sin red');
  app.estadoAgente.value = null;
  await app.consultarEstadoAgente();
  assert.match(app.mensajeEstadoAgente.value, /No se pudo/);

  // Validación local: vacío o demasiado largo no envía nada.
  for (const texto of ['', '   ', 'a'.repeat(4001)]) {
    app.mensajeAgente.value = texto;
    const antes = requests.length;
    await app.enviarAgente();
    assert.ok(app.errorAgente.value);
    assert.equal(requests.length, antes);
  }

  // Envío correcto: conversación, cuerpo JSON y limpieza del campo.
  app.mensajeAgente.value = app.ejemplosAgente[0].texto;
  response = ok(respuestaAgente());
  await app.enviarAgente();
  assert.equal(app.errorAgente.value, '');
  assert.equal(app.conversacion.value.length, 2);
  assert.equal(app.conversacion.value[1].respuesta.traza.ruta, 'atencion_cliente');
  assert.equal(app.mensajeAgente.value, '');
  const cuerpo = JSON.parse(requests.at(-1).options.body);
  assert.equal(requests.at(-1).url, '/agente');
  assert.equal(requests.at(-1).options.method, 'POST');
  assert.deepEqual(Object.keys(cuerpo).sort(), ['historial', 'mensaje']);
  assert.deepEqual(Array.from(cuerpo.historial), []);

  // CP-03: el agente pide la reseña y el siguiente mensaje continúa la conversación.
  app.nuevaConversacion();
  app.mensajeAgente.value = 'Analiza mi reseña';
  const pregunta = '¿Puedes pegar el texto de la reseña?';
  response = ok(respuestaAgente({estado: 'requiere_informacion', ruta: 'pedir_informacion', mensaje: pregunta,
    pregunta_aclaracion: pregunta, prediccion: null, respuesta_sugerida: null, acciones_recomendadas: [],
    traza: traza({ruta: 'pedir_informacion', herramienta_solicitada: null, herramienta_ejecutada: null,
      estado_herramienta: 'no_aplica', llamadas_llm: 1, herramientas_ejecutadas: 0})}));
  await app.enviarAgente();
  app.mensajeAgente.value = 'La batería dura muy poco';
  response = ok(respuestaAgente({ruta: 'analizar_resena'}));
  await app.enviarAgente();
  const continuacion = JSON.parse(requests.at(-1).options.body);
  assert.equal(continuacion.mensaje, 'La batería dura muy poco');
  assert.deepEqual(continuacion.historial.map(t => t.rol), ['usuario', 'agente']);
  assert.equal(continuacion.historial[0].texto, 'Analiza mi reseña');
  assert.equal(continuacion.historial[1].texto, pregunta);  // sin duplicar mensaje y pregunta

  // Historial acotado como en el backend.
  app.conversacion.value = Array.from({length: 20}, (_, i) => i % 2 === 0
    ? {id: 1000 + i, rol: 'usuario', texto: 'r'.repeat(3900)}
    : {id: 1000 + i, rol: 'agente', respuesta: respuestaAgente({mensaje: 'm'.repeat(3900)})});
  const historial = app.historialParaEnviar();
  assert.ok(historial.length <= 8);
  assert.ok(historial.reduce((t, h) => t + h.texto.length, 0) <= 12000);
  assert.ok(historial.every(h => h.texto.length <= 4000));

  // Prevención de envíos duplicados.
  app.nuevaConversacion();
  let terminar;
  response = () => new Promise(resolve => {terminar = resolve;});
  app.mensajeAgente.value = 'Hola';
  const pendiente = app.enviarAgente();
  assert.equal(app.enviandoAgente.value, true);
  const peticiones = requests.length;
  await app.enviarAgente();
  app.nuevaConversacion();
  assert.equal(requests.length, peticiones);
  terminar({ok: true, status: 200, json: async () => respuestaAgente({estado: 'fuera_de_alcance', ruta: 'fuera_de_alcance', prediccion: null})});
  await pendiente;
  assert.equal(app.enviandoAgente.value, false);
  assert.equal(app.conversacion.value.length, 2);

  // Errores: el mensaje se conserva y la conversación no cambia.
  const casos = [
    [() => ({ok: false, status: 503, json: async () => ({detail: 'OpinIA Agent no está configurado.'})}), /no está configurado/],
    [() => ({ok: false, status: 422, json: async () => ({detail: [{msg: 'x'}]})}), /no es válido/],
    [() => ({ok: false, status: 429, json: async () => { throw new Error('sin json'); }}), /Demasiadas/],
    [errorDeRed, /No se pudo conectar/],
    [ok({estado: 'completado'}), /formato inválido/],
  ];
  for (const [respuestaFalsa, esperado] of casos) {
    response = respuestaFalsa;
    app.mensajeAgente.value = 'Mensaje que debe conservarse';
    const turnos = app.conversacion.value.length;
    await app.enviarAgente();
    assert.match(app.errorAgente.value, esperado);
    assert.equal(app.mensajeAgente.value, 'Mensaje que debe conservarse');
    assert.equal(app.conversacion.value.length, turnos);
    assert.equal(app.enviandoAgente.value, false);
  }

  // Etiquetas visibles.
  assert.equal(app.etiquetaRuta('consultar_metricas'), 'métricas del modelo');
  assert.equal(app.etiquetaEstado('completado_con_respaldo'), 'Completado con respaldo');
  assert.equal(app.nombreMetrica('f1_macro_test'), 'F1-score macro (prueba)');

  // El HTML del agente solo usa interpolación de texto.
  assert.ok(!html.includes('v-html'));
  assert.ok(html.includes('role="log"'));
  assert.ok(html.includes('LLM SIMULADO'));
  console.log('OK: estado, validación, envío, continuación CP-03, historial acotado, duplicados, errores y trazabilidad del agente.');
})().catch(error => {console.error(error); process.exitCode = 1;});
