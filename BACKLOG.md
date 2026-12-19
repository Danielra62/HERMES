# HERMES — Backlog del proyecto

Backlog consolidado a partir del tablero **Plan para migrar HERMES** y del estado
conocido del repositorio al 17 de noviembre de 2026. Los números identifican
épicas y tareas; no necesariamente indican el orden global de ejecución.

## Estado general

- **Completado:** base de datos, protocolo TCP v2, envío de mensajes, envío de
  imágenes y fondos por TCP, e interfaz web unificada.
- **Completado:** consolidar el transporte de fondos e imágenes en TCP v2.
- **Completado:** disponibilidad, heartbeat y sondeo periódico de clientes.
- **Pendiente:** gestión visual de órdenes (3.3), validación del instalador en
  el laboratorio, empaquetado del admin con Docker y pruebas integrales.
- **Planificado para HERMES 0.2:** solicitar desde el admin el inicio del backup
  local en equipos registrados y mostrar el resultado de cada ejecución.

### Convenciones

- `[x]` Completado.
- `[ ]` Pendiente.
- `[~]` En curso.

## Épica 0 — Base técnica

- [x] **0.1 — Preparar MySQL/MariaDB para desarrollo.** Motor accesible para el
  equipo y configuración local documentada.
- [x] **0.2 — Definir el esquema de la base de datos.** Tablas para grupos,
  clientes y órdenes pendientes, con claves e índices.
- [x] **0.3 — Usar MySQL desde la capa de repositorio.** Conservar las funciones
  de acceso a grupos y clientes mientras se cambia el almacenamiento.
- [x] **0.4 — Migrar `clientes.json` a la base de datos.**
- [x] **0.5 — Definir el protocolo TCP v2.** Header fijo, tipos de orden,
  longitud, `order_id` y recepción exacta de bytes.
- [x] **0.6 — Migrar MENSAJE a TCP v2.**
- [x] **0.7 — Separar los requisitos del admin y del cliente.**
- [x] **0.0 — Corregir el arranque del cliente.** El listener TCP inicia
  directamente.

## Épica 1 — Imágenes y fondos por TCP

- [x] **1.1 — Hacer multihilo el listener del cliente.** Una ventana o conexión
  no bloquea la aceptación de órdenes nuevas.
- [x] **1.2 — Recibir y guardar payloads binarios.** El cliente lee el payload
  completo y lo guarda temporalmente.
- [x] **1.3 — Mostrar imágenes o aplicar fondos en el cliente.** Las imágenes se
  muestran en una ventana; los fondos se convierten y aplican desde una ruta
  local. Incluye validación, límites y limpieza de temporales.
- [x] **1.4 — Unificar la interfaz de envío de imágenes.** La vista permite
  enviar una imagen como fondo o ventana emergente a todos, un grupo o un equipo;
  muestra resultados y confirma la eliminación de grupos.
- [x] **1.5 — Enviar imágenes y fondos desde el admin por TCP v2.** Incluye
  validación/compresión de imágenes, almacenamiento local configurable y reporte
  por cliente.
- [x] **1.6 — Consolidar el transporte de fondos en TCP v2.** El cliente inicia
  directamente, el fondo se aplica desde un archivo local y el administrador
  solo conserva los endpoints de imagen/fondo binario v2.

## Épica 2 — Disponibilidad de clientes

- [x] **2.1 — Recibir heartbeats en el admin.** Listener v2 multihilo en el
  puerto dedicado `5006`; actualiza estado y última conexión de clientes
  registrados, ignora IPs desconocidas sin crear registros y confirma con ACK.
- [x] **2.2 — Enviar un ping desde el cliente al arrancar.** El cliente aprende
  la IP del admin al recibir una orden/sondeo en TCP y luego envía heartbeats
  periódicos sin configuración manual; el fallo no bloquea el listener.
- [~] **2.3 — Iniciar automáticamente el cliente desde el instalador Windows.**
  - El instalador ofrece el inicio al iniciar sesión para todos los usuarios,
    manteniendo el cliente en una sesión interactiva para mostrar ventanas.
  - Validar en un equipo de laboratorio la instalación, el inicio tras cerrar
    sesión/reiniciar y la eliminación del acceso de inicio al desinstalar.
  - No requiere el Programador de tareas de Windows.
- [x] **2.4 — Sondear clientes no disponibles periódicamente.** El admin hace
  un sondeo inmediato al arrancar y lo repite cada 30 minutos; marca disponibles
  a los que responden y usa actualizaciones SQL atómicas concurrentes con los
  heartbeats entrantes.

## Épica 3 — Cola de órdenes pendientes

- [x] **3.1 — Migrar el esquema y registrar órdenes persistentes por destinatario.**
  - En la revisión del 17-11-2026, `ordenes_pendientes` no tenía filas ni
    código consumidor, su FK `cliente_id` apuntaba a `clientes_migracion`
    (inexistente) y su valor por defecto de `estado` no coincidía con el
    `CHECK`. Se respaldó y migró la base SQLite; se conservaron los clientes y
    grupos y se verificó la integridad referencial.
  - Guardar la orden y una entrega por cada cliente destinatario antes del
    primer intento. Congelar los destinatarios de grupo/todos al crearla.
  - Conservar los datos necesarios para reconstruir la orden. Para imágenes y
    fondos, referenciar el `image_id` y conservar el archivo en `admin/storage`
    mientras existan entregas activas.
  - Usar estados de entrega `pendiente`, `enviando`, `confirmada`, `fallida`,
    `expirada` y `cancelada`; registrar los intentos de red por separado.
  - Implementados el comando de migración SQLite y el repositorio transaccional
    que crea una orden y sus entregas con los destinatarios congelados. La
    escritura quedó conectada al flujo de entrega en 3.2.
- [x] **3.2 — Entregar y reintentar órdenes al recuperar disponibilidad.**
  - Hacer un intento inmediato con límite total inicial propuesto de 10 s; los
    reintentos posteriores se ejecutan en segundo plano. La API conserva el
    patrón de respuesta actual y añade conteos de órdenes en cola e inciertas.
  - Activar el drenaje de la cola cuando heartbeat o sondeo confirmen un
    cliente; también recuperar y barrer pendientes al arrancar/periódicamente.
  - Reclamar entregas atómicamente, sin mantener transacciones abiertas durante
    operaciones de red, y recuperar entregas que queden `enviando` al reiniciar.
  - Un fallo antes de conectar es reintentable. Cualquier fallo después de
    conectar o iniciar el envío, incluido un error de `sendall`, es incierto.
    No reintentar automáticamente MENSAJE/IMAGEN inciertos; CAMBIAR_FONDO puede
    reintentarse porque aplicar el mismo fondo es idempotente.
  - El `order_id` enviado por TCP debe caber en el entero sin signo de 32 bits
    del header. Usar un ID distinto por intento en esta primera versión; no
    prometer entrega exactamente una vez ni deduplicación del lado cliente.
  - Valores iniciales: TTL de MENSAJE/IMAGEN 8 h,
    CAMBIAR_FONDO 7 días; reintentos tras 15 s, 1 min, 5 min, 15 min y 1 h,
    máximo 6 intentos; nueva orden de fondo cancela fondos anteriores
    pendientes del mismo equipo.
  - Las claves foráneas eliminan las entregas al borrar su cliente o su grupo.
    La advertencia de órdenes afectadas antes de borrar se incluye en 3.3.
  - Implementados el intento inmediato acotado a 10 s por equipo, el worker de
    reintentos, el drenaje por heartbeat/sondeo y la recuperación de envíos
    interrumpidos al arrancar. Todos los destinatarios se intentan en paralelo
    durante la petición; los intentos posteriores se procesan en lotes con un
    máximo de 32 conexiones simultáneas. Los intentos tienen IDs TCP distintos
    y las respuestas incluyen `encoladas` e `inciertas`. El worker se inicia
    desde `python -m admin.main`; la cola requiere SQLite y un solo proceso
    admin.
- [ ] **3.3 — Administrar órdenes pendientes desde la interfaz.**
  - Mostrar destinatario, tipo, fecha, estado, intentos y último error.
  - Permitir cancelar/eliminar una pendiente y reintentar manualmente una
    entrega fallida o incierta, advirtiendo que puede producirse un duplicado.
  - Advertir cuántas entregas pendientes serán eliminadas al borrar un
    cliente o un grupo.
  - Distinguir “confirmada por el cliente” de “vista por el usuario”; el ACK
    actual no garantiza que un popup haya sido visto.

## Épica 4 — Dockerización del admin

- [x] **4.1 — Convertir el admin a una aplicación web.** Flask sirve la interfaz
  y la API HTTP; se accede desde el navegador.
- [ ] **4.2 — Crear un Dockerfile para el admin.**
  - Instalar las dependencias y ejecutar la aplicación web en el contenedor.
  - Construir la imagen y comprobar que el admin responde.
- [ ] **4.3 — Desplegar el admin Dockerizado con almacenamiento persistente.**
  - Configurar el backend SQLite actual y persistir `hermes.db` en un volumen
    Docker; persistir también `admin/storage`.
  - No incluir MySQL/MariaDB, phpMyAdmin ni un servidor compartido de archivos
    salvo que una decisión posterior cambie el backend.
  - Publicar los puertos necesarios y documentar las reglas de firewall.
- [ ] **4.4 — Documentar el despliegue.**
  - Incluir puertos y reglas de firewall, variables de entorno y pasos para
    desplegar en un servidor desde cero.

## Épica 5 — Pruebas de Docker y red

- [ ] **5.1 — Probar la conectividad de un cliente Windows con el admin en LAN.**
  - Conectar desde un equipo Windows distinto del host Docker.
  - Registrar la dirección y los puertos que funcionen.
- [ ] **5.2 — Probar el envío de fondos e imágenes de extremo a extremo.**
  - Enviar desde el admin dockerizado a un cliente Windows real.
  - Comprobar integridad de los bytes y visualización correcta.
- [ ] **5.3 — Probar el ciclo de órdenes pendientes.**
  - Apagar o desconectar un cliente, enviarle una orden, restaurar su
    disponibilidad y verificar el reenvío automático.
- [ ] **5.4 — Probar el envío paralelo a los clientes registrados.**
  - Confirmar que todos reciben la orden y registrar el tiempo total.
- [ ] **5.5 — Automatizar las pruebas del despliegue.**
  - Agregar un servicio `test-runner` al Compose para ejecutar las pruebas de
    integración con un solo comando.

## Épica 6 — Inicio remoto del backup de oficinas (HERMES 0.2)

- [x] **6.1 — Verificar el flujo local de backup y acordar sus reglas.**
  - Revisión estática y contexto operativo del usuario: `use.bat` intenta
    cambiar a `C:\SystemScript\dist`, pero esa carpeta no existe; `VersionA.exe`
    está en `C:\SystemScript` e incluye `Backup.bat`. El usuario confirma que
    las oficinas tienen la misma estructura. HERMES fijará `C:\SystemScript`
    como directorio de trabajo para localizar el ejecutable y el marcador.
  - `VersionA` conserva las validaciones de Internet, día 15 o posterior y una
    ejecución por mes. Registra `last_run_date.txt` después de que `Backup.bat`
    devuelve código 0. El marcador es relativo al directorio de trabajo.
  - Contexto operativo: la ejecución manual suele tardar menos de dos minutos
    (estimación del usuario, no medición del Programador); el encargado comunica
    al día siguiente qué equipos faltan. El Programador sigue siendo el primer
    intento y HERMES se usará unos días después como alternativa por lote.
  - No se conocen casos de contenido local borrado sin que llegara el respaldo.
    La revisión estática observa que `Backup.bat` no comprueba explícitamente el
    resultado de `robocopy` antes del borrado; esto no constituye un fallo
    observado. Las credenciales de red del batch se usan, según el usuario, para
    acceder a la carpeta de destino.
  - No se observó elevación explícita en `use.bat` ni en `VersionA.py`; HERMES
    ejecutará con los permisos del proceso cliente, sin elevarlo. `VersionA.py`
    no muestra protección contra dos instancias; la protección de HERMES y la
    comprobación de proceso activo se validarán en 6.3/6.6.
  - Decisión: no modificar `VersionA.exe` ni reemplazar o desactivar el
    Programador de tareas existente. Las pruebas de ejecución y la documentación
    de uso para el usuario final se harán al validar y empaquetar la función.
- [x] **6.2 — Definir el acceso autorizado a la nueva orden.**
  - Decisión: usar TLS mutuo para la orden de backup en un endpoint dedicado
    propuesto en el puerto TCP 5007. Se conserva el puerto 5005 para las órdenes
    actuales y el 5006 para heartbeat. El cliente valida el certificado del admin
    y el admin valida el certificado del cliente destinatario. No aceptar esta
    orden por TCP sin cifrar ni permitir fallback silencioso.
  - La disponibilidad de 5007 en la red institucional aún debe probarse con un
    listener piloto; que no haya un listener en la PC local no confirma que la
    red/firewall permita la conexión.
  - Solo clientes de oficina habilitados para backup tendrán identidad/certificado
    provisionado; los clientes de laboratorio sin esa función no deben requerir
    certificados ni aceptar la nueva orden.
  - Las identidades serán propias de HERMES: no cambiar ni crear cuentas locales,
    contraseñas o credenciales usadas por ONPE. Usar una clave privada distinta
    por equipo, protegida con permisos de archivos/certificado para el proceso
    cliente; no empaquetar una misma clave privada en todos los instaladores.
    Guardar y cargar los certificados desde la ubicación privada de HERMES, sin
    instalarlos en el almacén global de confianza de Windows ni modificar
    certificados, archivos o configuración de ONPE.
  - Posponer la provisión de certificados reales; durante desarrollo y pruebas
    usar una CA y certificados de prueba. Definir/probar emisión, instalación
    protegida, renovación y revocación como requisito para habilitar producción.
  - En HERMES 0.2 la única operación nueva será iniciar el backup configurado;
    no aceptar comandos, rutas ni argumentos arbitrarios enviados por la red.
    Cualquier acción futura, como apagar equipos del laboratorio, requerirá
    una orden específica, autorización y planificación aparte.
- [x] **6.3 — Añadir la orden TCP v2 para iniciar el backup local.**
  - Añadir un tipo de orden documentado y manejarlo en el listener mTLS del
    puerto 5007, sin fallback al listener TCP actual.
  - Validar la ruta fija `C:\SystemScript\use.bat`, ejecutarla con el directorio
    de trabajo esperado y los permisos del cliente; no elevar el proceso.
  - Rechazar payloads inválidos y evitar ejecuciones simultáneas del mismo
    backup en un cliente.
  - El listener dedicado debe quedar deshabilitado si no hay certificados
    configurados; una configuración incompleta debe reportar el error sin
    impedir que continúe el listener legado de 5005. El ACK confirma inicio del
    proceso, no finalización del respaldo.
  - Implementado: `EJECUTAR_BACKUP` usa payload vacío;
    el listener requiere CA, certificado/clave del cliente y huella SHA-256
    fijada del certificado admin. El emisor admin fija también la huella del
    certificado del equipo seleccionado. Los archivos de prueba se configuran
    mediante `HERMES_BACKUP_TLS_CA_FILE`, `HERMES_BACKUP_TLS_CERT_FILE`,
    `HERMES_BACKUP_TLS_KEY_FILE` y `HERMES_BACKUP_ADMIN_CERT_SHA256`; el
    instalador y la interfaz de administración aún no están integrados.
  - La prueba reproducible usa certificados efímeros y loopback con puerto
    aleatorio; el lanzador está simulado y nunca ejecuta `use.bat`. La
    dependencia `cryptography` vive solo en `tests/requirements.txt`, no en los
    requisitos del cliente/admin ni en el instalador.
  - El piloto de conectividad en la red institucional y la integración del
    instalador se validan en 6.6.
- [ ] **6.4 — Informar el ciclo de vida y resultado de la ejecución.**
  - Diferenciar orden recibida, proceso iniciado y backup terminado; no tratar
    un ACK de recepción como confirmación de que el backup finalizó.
  - Registrar resultado, código de salida y errores de forma que sobrevivan a
    reinicios; definir cómo el cliente informa la finalización al admin.
  - Consultar y reportar `C:\SystemScript\last_run_date.txt`: una fecha del mes
    actual desde el día 15 indica que `VersionA` registró la ejecución de ese
    mes; archivo ausente o fecha anterior indica pendiente. La fecha se escribe
    tras recibir código de salida 0 de `Backup.bat`, por lo que este estado
    refleja el registro de `VersionA`, no una verificación independiente del
    contenido en el destino. Un cliente inaccesible o sin estado legible queda
    como desconocido.
  - El marcador se define como ruta relativa en `VersionA.py`; verificar cómo
    se resuelve en las instalaciones y usar el mismo directorio de trabajo al
    consultar el estado y al iniciar `use.bat`.
  - Persistir el estado mensual en una tabla separada relacionada con `clientes`,
    con una fila solo para equipos habilitados para backup. Los laboratorios sin
    esa función no requieren fila ni nuevos campos obligatorios en `clientes`;
    los datos todavía no reportados (fecha del marcador/última consulta) deben
    admitir `NULL`. Incluir la migración para SQLite y MySQL.
- [ ] **6.5 — Añadir el control de envío y resultados al admin.**
  - Añadir **Backup** al menú lateral. Permitir seleccionar uno o varios
    equipos registrados y enviar únicamente a los seleccionados; no incluir
    un selector de comandos ni destinos no registrados.
  - Tras el intento del Programador de tareas, ofrecer una acción por lote para
    iniciar el backup en los equipos registrados que figuren pendientes, sin
    tener que enviarlos uno por uno. Los equipos desconocidos requieren revisión
    del operador antes de incluirlos.
  - Pedir confirmación antes de iniciar el backup en los equipos seleccionados.
  - Mostrar por equipo identificado, con su IP actual, los estados de orden
    recibida, proceso iniciado, ejecución registrada por `VersionA` y resultado
    desconocido; un ACK de recepción no confirma que el respaldo haya llegado al
    destino.
  - Bloquear nuevos envíos al mismo equipo mientras la ejecución esté activa.
    Si se pierde el resultado y queda desconocido, exigir revisión y confirmación
    del operador antes de permitir otro intento; registrar esa confirmación.
- [ ] **6.6 — Empaquetar y validar el instalador HERMES 0.2.**
  - Incluir el cliente actualizado y conservar el mecanismo de instalación y
    actualización del instalador.
  - Probar en un entorno aislado o una PC piloto autorizada (sin habilitar las
    PCs de laboratorio excluidas): éxito, `use.bat` o ejecutable ausente,
    permisos insuficientes, backup ya activo, reglas de fecha/ejecución mensual
    y pérdida de conexión antes de recibir el resultado. Verificar también el
    directorio de trabajo `C:\SystemScript` y la lectura del marcador.
  - Documentar en `README.md` el uso de **Backup**, sus estados y la secuencia
    prevista: Programador de tareas primero y envío por lote de pendientes desde
    HERMES unos días después.
  - Usar certificados de prueba para validar la instalación en laboratorio;
    no incluirlos en el instalador de producción ni habilitar el backup en
    oficinas hasta completar la provisión y protección de certificados reales.
  - En la PC piloto, comprobar que ONPE sigue funcionando antes y después de
    instalar HERMES, sin modificar sus cuentas ni certificados.
  - No reemplazar ni desactivar el Programador de tareas existente hasta
    completar y aprobar estas pruebas.

## Decisiones técnicas vigentes

- El admin se ejecuta como aplicación web; el cliente es un proceso Windows y no
  se incluye en Docker.
- El transporte final de imágenes y fondos es TCP v2.
- SQLite en `hermes.db` es el backend predeterminado del repositorio; MySQL
  permanece como opción mediante `HERMES_USE_MYSQL=true`.
- El esquema SQLite de órdenes está migrado y el repositorio persistente ya lo
  usan los endpoints. El primer intento se realiza en paralelo durante la
  petición HTTP; las entregas que no pueden hacerse de inmediato quedan
  pendientes y un worker las reintenta en segundo plano al recuperar
  disponibilidad o durante el sondeo periódico. Los fallos posteriores a la
  conexión pueden quedar inciertos y no se reintentan automáticamente para
  MENSAJE/IMAGEN.
- El cliente inicia el listener TCP directamente.
- El admin usa un solo proceso para los listeners/schedulers actuales; revisar
  este supuesto antes de desplegar con varios workers web.
