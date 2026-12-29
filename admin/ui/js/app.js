/**
 * HERMES - Lógica de la Interfaz del Administrador
 */

document.addEventListener('DOMContentLoaded', async () => {
    // Referencias UI (Navegación)
    const navBtnElements = document.querySelectorAll('.nav-btn');
    const viewElements = document.querySelectorAll('.view');
    const loader = document.getElementById('loader');
    let gruposActuales = {};
    let backupEquipos = [];
    let backupEnProceso = false;
    const compararAlfabeticamente = (a, b) => a.localeCompare(
        b,
        'es',
        { sensitivity: 'base', numeric: true },
    );
    const ordenarGrupos = grupos => Object.entries(grupos)
        .sort(([grupoA], [grupoB]) => compararAlfabeticamente(grupoA, grupoB));
    const ordenarClientes = clientes => [...clientes].sort(
        (clienteA, clienteB) => compararAlfabeticamente(
            clienteA.nombre,
            clienteB.nombre,
        ) || compararAlfabeticamente(clienteA.ip, clienteB.ip),
    );

    loader.classList.remove('active');
    switchView('dashboard');
    await initDashboard();
    await initMessagesForm();
    await renderClientsList();
    setupEventListeners();

    // --- NAVEGACIÓN ---
    function switchView(targetId) {
        // Actualizar botones
        navBtnElements.forEach(btn => {
            btn.classList.toggle('active', btn.dataset.target === targetId);
        });
        
        // Actualizar vistas
        viewElements.forEach(view => {
            if(view.id === targetId) {
                view.classList.remove('hidden');
            } else {
                view.classList.add('hidden');
            }
        });

        // Refrescar datos según la vista
        if (targetId === 'dashboard') initDashboard();
        if (targetId === 'clientes') renderClientsList();
        if (targetId === 'backup') renderBackupList();
    }

    // --- CARGAR DATOS INICIALES ---
    async function initDashboard() {
        const totalEl = document.getElementById('dash-total-pcs');
        const groupsEl = document.getElementById('dash-total-groups');
        const errorEl = document.getElementById('dash-error');
        errorEl.classList.add('hidden');
        try {
            const [total, grupos] = await Promise.all([
                window.hermesApi.getTotalClientes(),
                window.hermesApi.getClientes(),
            ]);
            if (
                typeof total !== 'number'
                || !Number.isFinite(total)
                || !grupos
                || typeof grupos !== 'object'
                || Array.isArray(grupos)
                || grupos.error
            ) {
                throw new Error(grupos?.error || 'No se pudo cargar el resumen de HERMES.');
            }
            totalEl.textContent = total;
            groupsEl.textContent = Object.keys(grupos).length;
        } catch (error) {
            totalEl.textContent = '—';
            groupsEl.textContent = '—';
            errorEl.textContent = error.message || 'No se pudo cargar el resumen de HERMES.';
            errorEl.classList.remove('hidden');
        }
    }

    async function initMessagesForm() {
        const iconos = await window.hermesApi.getIconos();
        const select = document.getElementById('msg-icono');
        select.replaceChildren();
        iconos.forEach(ico => {
            const option = document.createElement('option');
            option.value = ico;
            option.textContent = ico.charAt(0).toUpperCase() + ico.slice(1);
            select.appendChild(option);
        });
    }

    async function renderClientsList() {
        const listEl = document.getElementById('cli-lista');
        const countEl = document.getElementById('cli-count');
        try {
            const grupos = await window.hermesApi.getClientes();
            if (
                !grupos
                || typeof grupos !== 'object'
                || Array.isArray(grupos)
                || grupos.error
                || Object.values(grupos).some(clientes => !Array.isArray(clientes))
            ) {
                throw new Error(grupos?.error || 'No se pudo cargar la lista de equipos.');
            }
            gruposActuales = grupos;
            syncGrupoSelects(Object.keys(grupos));
            renderClientsContent();
        } catch (error) {
            countEl.textContent = '—';
            listEl.replaceChildren();
            const message = document.createElement('p');
            message.className = 'error-msg';
            message.setAttribute('role', 'alert');
            message.textContent = error.message || 'No se pudo cargar la lista de equipos.';
            listEl.appendChild(message);
        }
    }

    function renderClientsContent() {
        const listEl = document.getElementById('cli-lista');
        const countEl = document.getElementById('cli-count');
        const total = Object.values(gruposActuales).reduce(
            (sum, clientes) => sum + clientes.length,
            0,
        );
        const query = document.getElementById('cli-search').value
            .trim()
            .toLocaleLowerCase('es');
        const grupoFiltro = document.getElementById('cli-filtro-grupo').value;
        countEl.textContent = total;
        listEl.replaceChildren();

        let gruposVisibles = 0;
        for (const [grupo, clientes] of ordenarGrupos(gruposActuales)) {
            if (grupoFiltro && grupo !== grupoFiltro) continue;
            const coincidencias = ordenarClientes(clientes).filter(({ nombre, ip }) => (
                !query
                || `${grupo} ${nombre} ${ip}`.toLocaleLowerCase('es').includes(query)
            ));
            if (query && coincidencias.length === 0) continue;

            const section = document.createElement('section');
            section.className = 'client-group';
            const heading = document.createElement('div');
            heading.className = 'client-group-heading';
            const title = document.createElement('h4');
            title.textContent = grupo;
            const groupCount = document.createElement('span');
            groupCount.textContent = String(coincidencias.length);
            heading.append(title, groupCount);
            section.appendChild(heading);

            if (coincidencias.length === 0) {
                const empty = document.createElement('p');
                empty.className = 'client-empty';
                empty.textContent = 'Sin equipos en este grupo.';
                section.appendChild(empty);
            } else {
                const table = document.createElement('table');
                table.className = 'client-table';
                const thead = document.createElement('thead');
                const headerRow = document.createElement('tr');
                ['Equipo', 'Dirección IP', 'Acciones'].forEach((label) => {
                    const cell = document.createElement('th');
                    cell.scope = 'col';
                    cell.textContent = label;
                    headerRow.appendChild(cell);
                });
                thead.appendChild(headerRow);
                const tbody = document.createElement('tbody');

                coincidencias.forEach(({ nombre, ip }) => {
                    const row = document.createElement('tr');
                    const nameCell = document.createElement('td');
                    const name = document.createElement('strong');
                    name.textContent = nombre;
                    nameCell.appendChild(name);
                    const ipCell = document.createElement('td');
                    ipCell.textContent = ip;
                    const actionsCell = document.createElement('td');
                    const actions = document.createElement('div');
                    actions.className = 'client-actions';
                    const edit = document.createElement('button');
                    edit.type = 'button';
                    edit.className = 'btn client-action';
                    edit.textContent = 'Editar';
                    edit.addEventListener('click', () => window.editCliente(grupo, nombre, ip));
                    const remove = document.createElement('button');
                    remove.type = 'button';
                    remove.className = 'btn client-action danger';
                    remove.textContent = 'Eliminar';
                    remove.addEventListener('click', () => window.removeCliente(grupo, ip));
                    actions.append(edit, remove);
                    actionsCell.appendChild(actions);
                    row.append(nameCell, ipCell, actionsCell);
                    tbody.appendChild(row);
                });

                table.append(thead, tbody);
                section.appendChild(table);
            }
            listEl.appendChild(section);
            gruposVisibles += 1;
        }

        if (gruposVisibles === 0) {
            const empty = document.createElement('p');
            empty.className = 'empty-state';
            empty.textContent = 'No hay equipos que coincidan con la búsqueda.';
            listEl.appendChild(empty);
        }
    }

    async function renderBackupList(selectionToKeep = []) {
        const body = document.getElementById('backup-equipos');
        const selector = document.getElementById('backup-cliente-habilitar');
        const error = document.getElementById('backup-error');
        if (!body || !selector) return;
        try {
            const respuesta = await window.hermesApi.getBackupEquipos();
            if (!respuesta.ok) throw new Error(respuesta.error || 'No se pudo cargar el estado de backup.');
            backupEquipos = [...respuesta.clientes].sort((equipoA, equipoB) =>
                compararAlfabeticamente(equipoA.grupo, equipoB.grupo)
                || compararAlfabeticamente(equipoA.nombre, equipoB.nombre)
                || compararAlfabeticamente(equipoA.ip, equipoB.ip));
            body.replaceChildren();

            if (backupEquipos.length === 0) {
                const row = document.createElement('tr');
                const cell = document.createElement('td');
                cell.colSpan = 6;
                cell.textContent = 'No hay equipos registrados.';
                row.appendChild(cell);
                body.appendChild(row);
            } else {
                backupEquipos.forEach((equipo) => {
                    const row = document.createElement('tr');
                    const selectionCell = document.createElement('td');
                    const checkbox = document.createElement('input');
                    checkbox.type = 'checkbox';
                    checkbox.className = 'backup-select';
                    checkbox.dataset.id = equipo.cliente_id;
                    checkbox.checked = selectionToKeep.includes(equipo.cliente_id);
                    checkbox.disabled = !equipo.habilitado || isBackupActivo(equipo);
                    checkbox.setAttribute('aria-label', `Seleccionar ${equipo.nombre}`);
                    selectionCell.appendChild(checkbox);

                    const clientCell = document.createElement('td');
                    const clientName = document.createElement('strong');
                    clientName.textContent = equipo.nombre;
                    const clientMeta = document.createElement('small');
                    clientMeta.textContent = `${equipo.ip} · ${equipo.grupo}`;
                    clientCell.append(clientName, clientMeta);

                    const executionCell = document.createElement('td');
                    const executionStatus = document.createElement('span');
                    executionStatus.className = `backup-status ${backupStatusClass(equipo.estado_ejecucion)}`;
                    executionStatus.textContent = equipo.habilitado
                        ? backupExecutionLabel(equipo.estado_ejecucion)
                        : (equipo.backup_configurado ? 'Deshabilitado' : 'No habilitado');
                    executionCell.appendChild(executionStatus);

                    const monthlyCell = document.createElement('td');
                    monthlyCell.textContent = equipo.habilitado
                        ? backupMonthlyLabel(equipo.estado_mensual)
                        : '—';
                    if (equipo.fecha_marcador) {
                        const marker = document.createElement('small');
                        marker.textContent = `Marcador: ${equipo.fecha_marcador}`;
                        monthlyCell.appendChild(marker);
                    }

                    const resultCell = document.createElement('td');
                    const resultParts = [];
                    if (equipo.codigo_salida !== null && equipo.codigo_salida !== undefined) {
                        resultParts.push(`Código: ${equipo.codigo_salida}`);
                    }
                    if (equipo.proceso_terminado_en) {
                        resultParts.push(formatBackupDate(equipo.proceso_terminado_en));
                    }
                    if (equipo.detalle) resultParts.push(equipo.detalle);
                    resultCell.textContent = resultParts.join(' · ') || 'Sin resultado';

                    const actionCell = document.createElement('td');
                    if (equipo.habilitado) {
                        const disableButton = document.createElement('button');
                        disableButton.type = 'button';
                        disableButton.className = 'btn client-action';
                        disableButton.textContent = 'Deshabilitar';
                        disableButton.disabled = isBackupActivo(equipo);
                        disableButton.addEventListener('click', () => disableBackup(equipo));
                        actionCell.appendChild(disableButton);
                    } else {
                        actionCell.textContent = '—';
                    }
                    row.append(
                        selectionCell,
                        clientCell,
                        executionCell,
                        monthlyCell,
                        resultCell,
                        actionCell,
                    );
                    body.appendChild(row);
                });
            }

            const actuales = backupEquipos.filter(equipo => !equipo.habilitado);
            selector.replaceChildren();
            const placeholder = document.createElement('option');
            placeholder.value = '';
            placeholder.textContent = actuales.length
                ? '-- Selecciona un equipo --'
                : 'Todos los equipos ya están habilitados';
            selector.appendChild(placeholder);
            actuales.forEach((equipo) => {
                const option = document.createElement('option');
                option.value = equipo.cliente_id;
                option.textContent = `${equipo.nombre} — ${equipo.ip} (${equipo.grupo})`;
                selector.appendChild(option);
            });
            document.getElementById('backup-btn-habilitar').disabled =
                backupEnProceso || actuales.length === 0;
            document.getElementById('backup-seleccionar-todos').checked = false;
            error.classList.add('hidden');
        } catch (exception) {
            error.textContent = exception.message;
            error.classList.remove('hidden');
            body.replaceChildren();
            const row = document.createElement('tr');
            const cell = document.createElement('td');
            cell.colSpan = 6;
            cell.textContent = 'No se pudo cargar la lista. Revisa la conexión con el admin.';
            row.appendChild(cell);
            body.appendChild(row);
        }
    }

    function isBackupActivo(equipo) {
        return ['enviando', 'orden_recibida', 'iniciado'].includes(equipo.estado_ejecucion);
    }

    function backupExecutionLabel(status) {
        return {
            desconocido: 'Desconocido · requiere revisión',
            enviando: 'Envío en curso',
            orden_recibida: 'Orden recibida',
            iniciado: 'Proceso iniciado',
            completado: 'Finalizado',
            fallido: 'Fallido',
        }[status] || 'Sin ejecución';
    }

    function backupMonthlyLabel(status) {
        return {
            registrado: 'Registrado por VersionA',
            pendiente: 'Pendiente',
            desconocido: 'Desconocido · revisar equipo',
        }[status] || 'Sin consultar';
    }

    function backupStatusClass(status) {
        if (status === 'completado') return 'is-success';
        if (status === 'fallido' || status === 'desconocido') return 'is-warning';
        if (isBackupActivo({ estado_ejecucion: status })) return 'is-active';
        return '';
    }

    function formatBackupDate(value) {
        const parsed = new Date(value);
        return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
    }

    async function disableBackup(equipo) {
        if (!confirm(`¿Deshabilitar el backup remoto para ${equipo.nombre} (${equipo.ip})?`)) return;
        const resultado = await window.hermesApi.deshabilitarBackup(equipo.cliente_id);
        if (!resultado.ok) {
            showBackupResult([resultado]);
            return;
        }
        await renderBackupList();
    }

    function selectedBackupIds() {
        return [...document.querySelectorAll('.backup-select:checked')]
            .map(checkbox => Number(checkbox.dataset.id));
    }

    function showBackupResult(resultados) {
        const container = document.getElementById('backup-resultados');
        container.textContent = resultados.map((resultado) => {
            const equipo = backupEquipos.find(
                item => item.cliente_id === resultado.cliente_id,
            );
            const nombre = equipo
                ? `${equipo.nombre} (${equipo.ip})`
                : resultado.cliente_id
                    ? `Equipo ${resultado.cliente_id}`
                    : 'Backup';
            const mensaje = resultado.ok
                ? `Estado: ${backupExecutionLabel(resultado.resultado?.estado_ejecucion || resultado.estado?.estado_ejecucion)}`
                : `Error: ${resultado.error || 'No se pudo completar la operación'}`;
            return `${nombre}: ${mensaje}`;
        }).join('\n');
        container.classList.remove('hidden');
    }

    window.removeCliente = async (grupo, ip) => {
        if (confirm(`¿Eliminar ${ip} de ${grupo}?`)) {
            const res = await window.hermesApi.removeCliente(grupo, ip);
            if (res.ok) { await renderClientsList(); await initDashboard(); }
            else alert(`Error: ${res.error}`);
        }
    };

    window.editCliente = async (grupo, nombre, ip) => {
        const nuevoNombre = prompt('Nombre del PC:', nombre);
        if (nuevoNombre === null) return;
        const nuevaIp = prompt('IP del PC:', ip);
        if (nuevaIp === null) return;

        const res = await window.hermesApi.editCliente(grupo, ip, nuevoNombre, nuevaIp);
        if (res.ok) await renderClientsList();
        else alert(`Error: ${res.error}`);
    };

    // --- EVENT LISTENERS PRINCIPALES ---
    function setupEventListeners() {
        // Navegación
        navBtnElements.forEach(btn => {
            btn.addEventListener('click', () => switchView(btn.dataset.target));
        });

        // ### WALLPAPER VIEW ###
        const inputImagen = document.getElementById('wp-file');
        const estadoSubida = document.getElementById('wp-upload-status');
        const vistaPrevia = document.getElementById('wp-preview');
        const vistaPreviaVacia = document.getElementById('wp-preview-empty');
        const selectorTipo = document.getElementById('wp-tipo');
        const btnAplicar = document.getElementById('btn-aplicar-fondo');
        const wpResult = document.getElementById('wp-resultados');
        const rbsWpTarget = document.getElementsByName('wp-target');
        const wpGrupoContainer = document.getElementById('wp-grupo-container');
        const wpUnoContainer = document.getElementById('wp-uno-container');
        const wpGrupoSelect = document.getElementById('wp-grupo');
        const wpClienteSelect = document.getElementById('wp-cliente-select');
        const limiteImagenBytes = 20 * 1024 * 1024;
        let imageId = null;
        let uploadingImage = false;
        let sendingImage = false;
        let previewUrl = null;

        function destinoImagenValido() {
            const destino = document.querySelector('input[name="wp-target"]:checked')?.value;
            if (destino === 'grupo') return Boolean(wpGrupoSelect.value);
            if (destino === 'equipo') return Boolean(wpClienteSelect.value);
            return destino === 'todos';
        }

        function actualizarBotonEnviar() {
            btnAplicar.disabled = !imageId
                || uploadingImage
                || sendingImage
                || !destinoImagenValido();
        }

        function mostrarErrorEnvio(mensaje) {
            wpResult.replaceChildren();
            const error = document.createElement('p');
            error.className = 'result-error';
            error.textContent = mensaje;
            wpResult.appendChild(error);
            wpResult.classList.remove('hidden');
        }

        function mostrarResultadoEnvio(resultado) {
            wpResult.replaceChildren();
            if (resultado.total === 0) {
                const aviso = document.createElement('p');
                aviso.className = 'result-warning';
                aviso.textContent = 'El destino no tiene equipos registrados; no se envió la imagen.';
                wpResult.appendChild(aviso);
                wpResult.classList.remove('hidden');
                return;
            }

            const resumen = document.createElement('p');
            if (resultado.fallidos === 0 && resultado.encoladas === 0) {
                resumen.textContent = `Envío exitoso: ${resultado.exitosos} de ${resultado.total} equipos.`;
            } else if (resultado.encoladas > 0) {
                resumen.className = 'result-warning';
                resumen.textContent = `${resultado.exitosos} de ${resultado.total} equipos confirmados; ${resultado.encoladas} en cola para reintento.`;
                if (resultado.inciertas > 0) {
                    resumen.textContent += ` ${resultado.inciertas} con resultado incierto.`;
                }
            } else if (resultado.inciertas > 0) {
                resumen.className = 'result-warning';
                resumen.textContent = `${resultado.inciertas} entregas tienen resultado incierto; no se reintentarán automáticamente.`;
            } else if (resultado.exitosos === 0) {
                resumen.className = 'result-error';
                resumen.textContent = `Falló el envío a los ${resultado.total} equipos.`;
            } else {
                resumen.className = 'result-warning';
                resumen.textContent = `Éxito parcial: ${resultado.exitosos} de ${resultado.total} equipos; ${resultado.fallidos} fallaron.`;
            }
            wpResult.appendChild(resumen);

            if (resultado.fallos?.length) {
                const tituloFallos = document.createElement('p');
                tituloFallos.className = 'failure-title';
                tituloFallos.textContent = resultado.encoladas > 0
                    ? 'Detalle de intentos:'
                    : 'Fallos por equipo:';
                const listaFallos = document.createElement('ul');
                resultado.fallos.forEach(({ ip, error }) => {
                    const fallo = document.createElement('li');
                    fallo.textContent = `${ip}: ${error}`;
                    listaFallos.appendChild(fallo);
                });
                wpResult.append(tituloFallos, listaFallos);
            }
            wpResult.classList.remove('hidden');
        }

        inputImagen.addEventListener('change', async () => {
            const archivo = inputImagen.files[0] || null;
            imageId = null;
            actualizarBotonEnviar();
            wpResult.classList.add('hidden');
            if (previewUrl) {
                URL.revokeObjectURL(previewUrl);
                previewUrl = null;
            }
            vistaPrevia.removeAttribute('src');
            vistaPrevia.classList.add('hidden');
            vistaPreviaVacia.classList.remove('hidden');

            if (!archivo) {
                estadoSubida.textContent = 'Selecciona una imagen (máximo 20 MB).';
                return;
            }
            if (archivo.size > limiteImagenBytes) {
                estadoSubida.textContent = 'La imagen supera el máximo permitido de 20 MB';
                inputImagen.value = '';
                return;
            }

            previewUrl = URL.createObjectURL(archivo);
            vistaPrevia.src = previewUrl;
            vistaPrevia.classList.remove('hidden');
            vistaPreviaVacia.classList.add('hidden');

            uploadingImage = true;
            inputImagen.disabled = true;
            estadoSubida.textContent = 'Subiendo imagen...';
            actualizarBotonEnviar();
            try {
                const resultado = await window.hermesApi.subirImagen(archivo);
                if (!resultado.ok || !resultado.image_id) {
                    estadoSubida.textContent = resultado.error || 'No se pudo subir la imagen.';
                    return;
                }
                imageId = resultado.image_id;
                estadoSubida.textContent = 'Imagen subida y lista para enviar.';
            } catch {
                estadoSubida.textContent = 'No se pudo conectar con el servidor. Comprueba que el admin esté activo e inténtalo de nuevo.';
            } finally {
                uploadingImage = false;
                inputImagen.disabled = false;
                inputImagen.value = '';
                actualizarBotonEnviar();
            }
        });

        window.addEventListener('beforeunload', () => {
            if (previewUrl) URL.revokeObjectURL(previewUrl);
        });

        // Mostrar/ocultar selectores según el radio elegido
        rbsWpTarget.forEach(rb => {
            rb.addEventListener('change', () => {
                wpGrupoContainer.classList.add('hidden');
                wpUnoContainer.classList.add('hidden');

                if (rb.value === 'grupo') {
                    wpGrupoContainer.classList.remove('hidden');
                } else if (rb.value === 'equipo') {
                    wpUnoContainer.classList.remove('hidden');
                    wpClienteSelect.replaceChildren();
                    const placeholder = document.createElement('option');
                    placeholder.value = '';
                    placeholder.textContent = '-- Selecciona un equipo --';
                    wpClienteSelect.appendChild(placeholder);
                    for (const [grupo, clientes] of ordenarGrupos(gruposActuales)) {
                        const optGroup = document.createElement('optgroup');
                        optGroup.label = grupo;
                        ordenarClientes(clientes).forEach(({ nombre, ip }) => {
                            const opt = document.createElement('option');
                            opt.value = ip;
                            opt.textContent = `${nombre} — ${ip}`;
                            optGroup.appendChild(opt);
                        });
                        wpClienteSelect.appendChild(optGroup);
                    }
                }
                actualizarBotonEnviar();
            });
        });

        wpGrupoSelect.addEventListener('change', actualizarBotonEnviar);
        wpClienteSelect.addEventListener('change', actualizarBotonEnviar);

        btnAplicar.addEventListener('click', async () => {
            if (!imageId || !destinoImagenValido() || sendingImage) return;
            const destino = document.querySelector('input[name="wp-target"]:checked').value;
            const solicitud = {
                image_id: imageId,
                tipo: selectorTipo.value,
                destino,
            };
            if (destino === 'grupo') solicitud.grupo = wpGrupoSelect.value;
            if (destino === 'equipo') solicitud.ip = wpClienteSelect.value;

            sendingImage = true;
            btnAplicar.textContent = 'Enviando...';
            actualizarBotonEnviar();
            wpResult.classList.add('hidden');
            try {
                const resultado = await window.hermesApi.enviarImagen(solicitud);
                if (resultado.error) {
                    mostrarErrorEnvio(resultado.error);
                    if (resultado.error.toLowerCase().includes('identificador de imagen')) {
                        imageId = null;
                        estadoSubida.textContent = 'El identificador expiró o ya no existe. Selecciona y sube la imagen de nuevo.';
                    }
                    return;
                }
                mostrarResultadoEnvio(resultado);
            } catch {
                mostrarErrorEnvio('No se pudo conectar con el servidor. Comprueba que el admin esté activo e inténtalo de nuevo.');
            } finally {
                sendingImage = false;
                btnAplicar.textContent = 'Enviar imagen';
                actualizarBotonEnviar();
            }
        });

         // ### MESSAGES VIEW ###
        const btnSendMsg = document.getElementById('btn-enviar-msg');
        const rbsMsgTarget = document.getElementsByName('msg-target');
        const msgGrupoContainer = document.getElementById('msg-grupo-container');
        const msgIpContainer = document.getElementById('msg-ip-container');
        const msgClienteSelect = document.getElementById('msg-cliente-select');
        const msgResult = document.getElementById('msg-resultados');
        const msgTituloInput = document.getElementById('msg-titulo');
        const msgTextoInput = document.getElementById('msg-texto');
        const msgIconoSelect = document.getElementById('msg-icono');
        const msgPreviewIcon = document.getElementById('msg-preview-icon');
        const msgPreviewTitle = document.getElementById('msg-preview-title');
        const msgPreviewText = document.getElementById('msg-preview-text');
        const msgPreviewTarget = document.getElementById('msg-preview-target');

        function actualizarVistaPreviaMensaje() {
            const titulo = msgTituloInput.value.trim();
            const texto = msgTextoInput.value.trim();
            const tipoDestino = document.querySelector('input[name="msg-target"]:checked').value;
            let destino = 'Todos los clientes';
            if (tipoDestino === 'grupo') {
                destino = document.getElementById('msg-grupo').value || 'Selecciona un grupo';
            } else if (tipoDestino === 'uno') {
                const opcion = msgClienteSelect.selectedOptions[0];
                destino = opcion?.value
                    ? opcion.textContent
                    : 'Selecciona un equipo';
            }

            msgPreviewIcon.textContent =
                msgIconoSelect.selectedOptions[0]?.textContent || 'Info';
            msgPreviewTitle.textContent = titulo || 'Título del mensaje';
            msgPreviewText.textContent = texto || 'El cuerpo del mensaje aparecerá aquí.';
            msgPreviewTarget.textContent = `Para: ${destino}`;
        }

        // Mostrar/ocultar selectores según el radio elegido
        rbsMsgTarget.forEach(rb => {
            rb.addEventListener('change', async () => {
                msgGrupoContainer.classList.add('hidden');
                msgIpContainer.classList.add('hidden');

                if (rb.value === 'grupo') {
                    msgGrupoContainer.classList.remove('hidden');
                } else if (rb.value === 'uno') {
                    msgIpContainer.classList.remove('hidden');
                    // Cargar lista de clientes en el select
                    const grupos = await window.hermesApi.getClientes();
                    msgClienteSelect.replaceChildren();
                    const placeholder = document.createElement('option');
                    placeholder.value = '';
                    placeholder.textContent = '-- Selecciona un equipo --';
                    msgClienteSelect.appendChild(placeholder);
                    for (const [grupo, clientes] of ordenarGrupos(grupos)) {
                        const optGroup = document.createElement('optgroup');
                        optGroup.label = grupo;
                        ordenarClientes(clientes).forEach(({ nombre, ip }) => {
                            const opt = document.createElement('option');
                            opt.value = ip;
                            opt.textContent = `${nombre} — ${ip}`;
                            optGroup.appendChild(opt);
                        });
                        msgClienteSelect.appendChild(optGroup);
                    }
                    actualizarVistaPreviaMensaje();
                }
            });
        });

        [msgTituloInput, msgTextoInput].forEach(input => {
            input.addEventListener('input', actualizarVistaPreviaMensaje);
        });
        [msgIconoSelect, msgClienteSelect, document.getElementById('msg-grupo')]
            .forEach(select => select.addEventListener('change', actualizarVistaPreviaMensaje));
        rbsMsgTarget.forEach(radio => {
            radio.addEventListener('change', actualizarVistaPreviaMensaje);
        });
        actualizarVistaPreviaMensaje();

        btnSendMsg.addEventListener('click', async () => {
            const titulo = msgTituloInput.value;
            const texto = msgTextoInput.value;
            const icono = msgIconoSelect.value;
            const targetType = document.querySelector('input[name="msg-target"]:checked').value;

            if (targetType === 'uno' && !msgClienteSelect.value) {
                alert('Selecciona un equipo de la lista');
                return;
            }

            btnSendMsg.disabled = true;
            btnSendMsg.textContent = 'Enviando...';
            msgResult.classList.add('hidden');

            let res;
            if (targetType === 'todos') {
                res = await window.hermesApi.mensajeTodos(titulo, texto, icono);
            } else if (targetType === 'grupo') {
                const grupo = document.getElementById('msg-grupo').value;
                res = await window.hermesApi.mensajeGrupo(grupo, titulo, texto, icono);
            } else {
                const ip = msgClienteSelect.value;
                res = await window.hermesApi.mensajeUno(ip, titulo, texto, icono);
            }

            msgResult.textContent = JSON.stringify(res, null, 2);
            msgResult.classList.remove('hidden');
            btnSendMsg.disabled = false;
            btnSendMsg.textContent = 'Enviar Mensaje';
        });

        // ### BACKUP VIEW ###
        const backupBody = document.getElementById('backup-equipos');
        const backupEnableButton = document.getElementById('backup-btn-habilitar');
        const backupRefreshButton = document.getElementById('backup-btn-actualizar');
        const backupPendingButton = document.getElementById('backup-btn-pendientes');
        const backupSendButton = document.getElementById('backup-btn-enviar');
        const backupSelectAll = document.getElementById('backup-seleccionar-todos');

        backupEnableButton.addEventListener('click', async () => {
            const clienteId = Number(document.getElementById('backup-cliente-habilitar').value);
            const error = document.getElementById('backup-error');
            error.classList.add('hidden');
            if (!clienteId) {
                error.textContent = 'Selecciona un equipo para habilitar.';
                error.classList.remove('hidden');
                return;
            }
            backupEnableButton.disabled = true;
            backupEnableButton.textContent = 'Habilitando...';
            try {
                const resultado = await window.hermesApi.habilitarBackup(clienteId);
                if (!resultado.ok) throw new Error(resultado.error || 'No se pudo habilitar el equipo.');
                await renderBackupList();
            } catch (exception) {
                error.textContent = exception.message;
                error.classList.remove('hidden');
            } finally {
                backupEnableButton.disabled = false;
                backupEnableButton.textContent = 'Habilitar';
            }
        });

        backupSelectAll.addEventListener('change', () => {
            document.querySelectorAll('.backup-select:not(:disabled)').forEach((checkbox) => {
                checkbox.checked = backupSelectAll.checked;
            });
        });

        backupRefreshButton.addEventListener('click', async () => {
            const ids = backupEquipos
                .filter(equipo => equipo.habilitado)
                .map(equipo => equipo.cliente_id);
            if (!ids.length) {
                showBackupResult([{ cliente_id: null, ok: false, error: 'No hay equipos habilitados.' }]);
                return;
            }
            await runBackupOperation(
                backupRefreshButton,
                'Consultando...',
                async () => {
                    const respuesta = await window.hermesApi.consultarBackup(ids);
                    if (!respuesta.ok) throw new Error(respuesta.error || 'No se pudieron consultar los equipos.');
                    showBackupResult(respuesta.resultados);
                },
                [],
            );
        });

        backupPendingButton.addEventListener('click', async () => {
            const ids = backupEquipos
                .filter(equipo => (
                    equipo.habilitado
                    && equipo.estado_mensual === 'pendiente'
                    && !isBackupActivo(equipo)
                    && equipo.estado_ejecucion !== 'desconocido'
                ))
                .map(equipo => equipo.cliente_id);
            if (!ids.length) {
                showBackupResult([{
                    cliente_id: null,
                    ok: false,
                    error: 'No hay equipos habilitados con estado pendiente confirmado. Actualiza estados o revisa los desconocidos.',
                }]);
                return;
            }
            await sendBackups(ids);
        });

        backupSendButton.addEventListener('click', async () => {
            await sendBackups(selectedBackupIds());
        });

        async function sendBackups(ids) {
            if (!ids.length) {
                showBackupResult([{
                    cliente_id: null,
                    ok: false,
                    error: 'Selecciona al menos un equipo habilitado.',
                }]);
                return;
            }
            const equipos = ids
                .map(id => backupEquipos.find(equipo => equipo.cliente_id === id))
                .filter(Boolean);
            const desconocidos = equipos.filter(equipo => (
                equipo.estado_ejecucion === 'desconocido'
                || equipo.estado_mensual === 'desconocido'
            ));
            const resumen = equipos
                .map(equipo => `${equipo.nombre} (${equipo.ip})`)
                .join('\n');
            if (!confirm(`Se iniciará el backup en ${equipos.length} equipo(s):\n\n${resumen}\n\n¿Deseas continuar?`)) {
                return;
            }

            let operador = '';
            if (desconocidos.length) {
                const detalle = desconocidos
                    .map(equipo => `${equipo.nombre} (${equipo.ip})`)
                    .join('\n');
                if (!confirm(
                    `Estos equipos tienen un resultado desconocido y requieren revisión:\n\n${detalle}\n\nConfirmas que revisaste el estado y autorizas un nuevo intento?`,
                )) {
                    return;
                }
                operador = prompt('Registra quién revisó y confirmó el nuevo intento (nombre o usuario):') || '';
                if (!operador.trim()) {
                    alert('Debes identificar quién confirma el reintento.');
                    return;
                }
            }

            await runBackupOperation(
                backupSendButton,
                'Enviando...',
                async () => {
                    const respuesta = await window.hermesApi.enviarBackup(
                        ids,
                        desconocidos.map(equipo => equipo.cliente_id),
                        operador,
                    );
                    if (!respuesta.ok) throw new Error(respuesta.error || 'No se pudo iniciar el envío.');
                    showBackupResult(respuesta.resultados);
                },
                ids,
            );
        }

        async function runBackupOperation(button, label, action, idsToKeep) {
            if (backupEnProceso) return;
            backupEnProceso = true;
            const originalLabel = button.textContent;
            const controls = [backupEnableButton, backupRefreshButton, backupPendingButton, backupSendButton];
            controls.forEach(control => { control.disabled = true; });
            button.textContent = label;
            const poll = window.setInterval(() => {
                if (document.getElementById('backup').classList.contains('hidden')) return;
                renderBackupList(idsToKeep);
            }, 1200);
            try {
                await action();
            } catch (exception) {
                showBackupResult([{ cliente_id: null, ok: false, error: exception.message }]);
            } finally {
                window.clearInterval(poll);
                backupEnProceso = false;
                controls.forEach(control => { control.disabled = false; });
                button.textContent = originalLabel;
                await renderBackupList(idsToKeep);
            }
        }

        // ### CLIENTS VIEW ###
        const btnAddCli = document.getElementById('btn-add-cliente');
        const divError = document.getElementById('cli-error');
        const selectGrupo = document.getElementById('cli-grupo');
        const inputNombre = document.getElementById('cli-nueva-nombre');
        const inputIp = document.getElementById('cli-nueva-ip');

        document.getElementById('cli-search')
            .addEventListener('input', renderClientsContent);
        document.getElementById('cli-filtro-grupo')
            .addEventListener('change', renderClientsContent);

        btnAddCli.addEventListener('click', async () => {
            const grupo = selectGrupo.value;
            const nombre = inputNombre.value.trim();
            const ip = inputIp.value.trim();
            divError.classList.add('hidden');

            if (!nombre || !ip) {
                divError.textContent = 'Ingrese nombre e IP';
                divError.classList.remove('hidden');
                return;
            }

            const res = await window.hermesApi.addCliente(grupo, nombre, ip);
            if (res.ok) {
                inputNombre.value = '';
                inputIp.value = '';
                await renderClientsList();
                await initDashboard();
            } else {
                divError.textContent = res.error;
                divError.classList.remove('hidden');
            }
            
        });

        // Crear grupo
        const btnAddGrupo = document.getElementById('btn-add-grupo');
        const inputNuevoGrupo = document.getElementById('cli-nuevo-grupo');
        const errorGrupo = document.getElementById('cli-grupo-error');

        btnAddGrupo.addEventListener('click', async () => {
            const nombre = inputNuevoGrupo.value.trim();
            errorGrupo.classList.add('hidden');

            if (!nombre) {
                errorGrupo.textContent = 'Ingrese un nombre para el grupo';
                errorGrupo.classList.remove('hidden');
                return;
            }

            const res = await window.hermesApi.addGrupo(nombre);
            if (res.ok) {
                inputNuevoGrupo.value = '';
                await renderClientsList();
                await initDashboard();
            } else {
                errorGrupo.textContent = res.error;
                errorGrupo.classList.remove('hidden');
            }
        });

        // Eliminar grupo
        const btnRemoveGrupo = document.getElementById('btn-remove-grupo');
        const errorGrupo2 = document.getElementById('cli-grupo-error2');
        const groupDeleteModal = document.getElementById('group-delete-modal');
        const groupDeleteMessage = document.getElementById('group-delete-message');
        const groupDeleteCancel = document.getElementById('group-delete-cancel');
        const groupDeleteConfirm = document.getElementById('group-delete-confirm');
        let grupoPendienteEliminar = null;
        let focoAntesDeModal = null;

        function cerrarModalEliminarGrupo() {
            groupDeleteModal.classList.add('hidden');
            grupoPendienteEliminar = null;
            if (focoAntesDeModal?.isConnected) focoAntesDeModal.focus();
        }

        function abrirModalEliminarGrupo(nombre, cantidad) {
            grupoPendienteEliminar = nombre;
            focoAntesDeModal = document.activeElement;
            groupDeleteMessage.textContent = cantidad > 0
                ? `El grupo ${nombre} tiene ${cantidad} ${cantidad === 1 ? 'equipo; se eliminará' : 'equipos; se eliminarán'} junto con él. Esta acción no se puede deshacer.`
                : `El grupo ${nombre} tiene 0 equipos. No hay equipos que eliminar. Esta acción no se puede deshacer.`;
            groupDeleteModal.classList.remove('hidden');
            groupDeleteCancel.focus();
        }

        btnRemoveGrupo.addEventListener('click', async () => {
            const nombre = document.getElementById('cli-grupo-eliminar').value;
            errorGrupo2.classList.add('hidden');

            if (!nombre) {
                errorGrupo2.textContent = 'Selecciona un grupo para eliminar';
                errorGrupo2.classList.remove('hidden');
                return;
            }

            const equipos = gruposActuales[nombre] || [];
            abrirModalEliminarGrupo(nombre, equipos.length);
        });

        groupDeleteCancel.addEventListener('click', cerrarModalEliminarGrupo);
        groupDeleteModal.addEventListener('click', (event) => {
            if (event.target === groupDeleteModal) cerrarModalEliminarGrupo();
        });
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' && !groupDeleteModal.classList.contains('hidden')) {
                cerrarModalEliminarGrupo();
            }
        });
        groupDeleteConfirm.addEventListener('click', async () => {
            if (!grupoPendienteEliminar) return;
            const nombre = grupoPendienteEliminar;
            groupDeleteConfirm.disabled = true;
            groupDeleteCancel.disabled = true;
            groupDeleteConfirm.textContent = 'Eliminando...';
            try {
                const resultado = await window.hermesApi.removeGrupo(nombre);
                if (!resultado.ok) {
                    errorGrupo2.textContent = resultado.error || 'No se pudo eliminar el grupo.';
                    errorGrupo2.classList.remove('hidden');
                    cerrarModalEliminarGrupo();
                    return;
                }
                cerrarModalEliminarGrupo();
                await renderClientsList();
                await initDashboard();
            } catch {
                errorGrupo2.textContent = 'No se pudo conectar con el servidor. Comprueba que el admin esté activo e inténtalo de nuevo.';
                errorGrupo2.classList.remove('hidden');
                cerrarModalEliminarGrupo();
            } finally {
                groupDeleteConfirm.disabled = false;
                groupDeleteCancel.disabled = false;
                groupDeleteConfirm.textContent = 'Eliminar';
            }
        });
    }

    // MANTENER SINCRONIZADO WAWLLPAPERS, MENSAJES Y CLIENTES 

    function syncGrupoSelects(grupos) {
    const gruposOrdenados = [...grupos].sort(compararAlfabeticamente);
    const selectIds = [
        'cli-grupo',
        'wp-grupo',
        'msg-grupo',
        'cli-grupo-eliminar',
        'cli-filtro-grupo',
    ];
    selectIds.forEach(id => {
        const sel = document.getElementById(id);
        if (!sel) return;
        const current = sel.value;
        sel.replaceChildren();
        if (id === 'cli-grupo-eliminar') {
            const placeholder = document.createElement('option');
            placeholder.value = '';
            placeholder.textContent = '-- Selecciona un grupo --';
            sel.appendChild(placeholder);
        } else if (id === 'cli-filtro-grupo') {
            const placeholder = document.createElement('option');
            placeholder.value = '';
            placeholder.textContent = 'Todos los grupos';
            sel.appendChild(placeholder);
        }
        gruposOrdenados.forEach(g => {
            const opt = document.createElement('option');
            opt.value = g;
            opt.textContent = g;
            sel.appendChild(opt);
        });
        // Restaurar selección previa si sigue existiendo
        if ([...sel.options].some(o => o.value === current)) sel.value = current;
    });
}
});
