import streamlit as st
import textwrap
import unicodedata
import io
import json
import os
from datetime import datetime
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, NumberObject, TextStringObject
from google import genai
from google.genai import types

ARCHIVO_LOGO = "logo_labcare.png"
ARCHIVO_CATALOGO = "catalogo_labcare.json"
CARPETA_MANUALES = "manuales_labcare"

os.makedirs(CARPETA_MANUALES, exist_ok=True)

# --- CONFIGURACIÓN DE PÁGINA CON ÍCONO Y TEMA LABCARE ---
st.set_page_config(
    page_title="Labcare Ingeniería Biomédica | Gestión Inteligente de Soporte",
    page_icon=ARCHIVO_LOGO if os.path.exists(ARCHIVO_LOGO) else "🟢",
    layout="wide"
)

# --- ESTILOS CORPORATIVOS VERDE LABCARE (#19938E) ---
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 2.2rem !important;
        padding-bottom: 2rem !important;
    }
    div.stButton > button[kind="primary"] {
        background-color: #19938E;
        border-color: #19938E;
        color: white;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #137672;
        border-color: #137672;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #19938E !important;
        border-bottom-color: #19938E !important;
    }
    .titulo-labcare {
        color: #19938E;
        font-size: 1.85rem;
        font-weight: 700;
        margin-bottom: 0.2rem;
        line-height: 1.25;
    }
    .subtitulo-labcare {
        color: #5A6A6E;
        font-size: 0.96rem;
        margin-top: 0;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# --- ENCABEZADO CON LOGO VERTICAL DE LABCARE ---
col_logo, col_titulo = st.columns([0.85, 5.15], vertical_alignment="center")

with col_logo:
    if os.path.exists(ARCHIVO_LOGO):
        st.image(ARCHIVO_LOGO, width=105)
    else:
        st.markdown("<h3 style='color:#19938E; margin:0; text-align:center;'>Labcare</h3>", unsafe_allow_html=True)

with col_titulo:
    st.markdown(
        '<div class="titulo-labcare">Labcare Ingeniería Biomédica | Gestión Inteligente de Soporte</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<p class="subtitulo-labcare">Automatización documental con IA, troubleshooting asistido y formato oficial PS-F 019 (V8)</p>',
        unsafe_allow_html=True
    )

st.divider()


# --- FUNCIONES DE PERSISTENCIA PARA EQUIPOS, PROTOCOLOS Y REPUESTOS ---
def cargar_catalogo():
    if os.path.exists(ARCHIVO_CATALOGO):
        try:
            with open(ARCHIVO_CATALOGO, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def guardar_catalogo(catalogo):
    with open(ARCHIVO_CATALOGO, "w", encoding="utf-8") as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=2)


if "catalogo_equipos" not in st.session_state:
    st.session_state["catalogo_equipos"] = cargar_catalogo()


# --- FUNCIÓN PARA EXTRAER TEXTO RELEVANTE DE MANUALES PDF/TXT ---
def buscar_en_manuales(rutas_manuales, consulta, max_caracteres=14000):
    if not rutas_manuales:
        return ""
    palabras_clave = [p.lower() for p in consulta.split() if len(p) >= 3]
    fragmentos_relevantes = []
    fragmentos_generales = []

    for ruta in rutas_manuales:
        if not os.path.exists(ruta):
            continue
        nombre_doc = os.path.basename(ruta)
        try:
            if ruta.lower().endswith(".pdf"):
                reader = PdfReader(ruta)
                for idx_pag, page in enumerate(reader.pages):
                    texto_pag = page.extract_text() or ""
                    if not texto_pag.strip():
                        continue
                    texto_lower = texto_pag.lower()
                    if any(pk in texto_lower for pk in palabras_clave):
                        fragmentos_relevantes.append(
                            f"[{nombre_doc} - Pag. {idx_pag + 1}]:\n{texto_pag[:1800]}"
                        )
                    elif len(fragmentos_generales) < 3:
                        fragmentos_generales.append(
                            f"[{nombre_doc} - Pag. {idx_pag + 1}]:\n{texto_pag[:1200]}"
                        )
            else:
                with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
                    contenido = f.read()
                    fragmentos_relevantes.append(f"[{nombre_doc}]:\n{contenido[:6000]}")
        except Exception:
            continue

    resultado = "\n\n".join(fragmentos_relevantes if fragmentos_relevantes else fragmentos_generales)
    return resultado[:max_caracteres]


# --- FUNCIÓN DE CONSULTA A GEMINI CON ROTACIÓN AUTOMÁTICA ENTRE MODELOS ---
def consultar_gemini_con_respaldo(api_key, contenidos):
    modelos = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    client = genai.Client(api_key=api_key)
    ultimo_error = None
    for nombre_modelo in modelos:
        try:
            resp = client.models.generate_content(
                model=nombre_modelo,
                contents=contenidos
            )
            return resp.text, nombre_modelo
        except Exception as e:
            ultimo_error = e
            if "429" in str(e) or "404" in str(e):
                continue
            raise e
    raise ultimo_error


# --- FUNCIÓN PARA LIMPIAR TILDES Y EVITAR CUADROS ROTOS EN EL PDF ---
def limpiar_texto_pdf(texto):
    if not texto:
        return ""
    normalizado = unicodedata.normalize("NFD", str(texto))
    sin_tildes = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    return sin_tildes


# --- FUNCIÓN PARA DIVIDIR BLOQUES DE TEXTO EN LÍNEAS EXACTAS DEL PDF ---
def dividir_en_lineas(texto, ancho_max=122, num_lineas=12):
    texto_limpio = limpiar_texto_pdf(texto)
    lineas_resultado = []
    for parrafo in texto_limpio.split("\n"):
        linea_depurada = " ".join(parrafo.split())
        if not linea_depurada:
            continue
        envueltas = textwrap.wrap(
            linea_depurada,
            width=ancho_max,
            break_long_words=False,
            replace_whitespace=True
        )
        lineas_resultado.extend(envueltas)
    lineas_resultado = lineas_resultado[:num_lineas]
    while len(lineas_resultado) < num_lineas:
        lineas_resultado.append("")
    return lineas_resultado


# --- FUNCIÓN PARA FORMATEAR DE MANERA ORDENADA EL CUERPO DEL REPORTE ---
def construir_texto_organizado(tipo_serv, actividades, notas, motivo=""):
    bloques = []
    if motivo and motivo.strip():
        bloques.append(f"DIAGNOSTICO / MOTIVO: {motivo.strip().rstrip('.')}.")

    if actividades:
        items_limpios = [act.strip().rstrip(";.") for act in actividades if act.strip()]
        # Si son pocas actividades (<= 5), se listan una por renglón con guion;
        # si son muchas (6 a 10), se agrupan ordenadamente en pasos numerados para que quepan en las 12 líneas.
        if len(items_limpios) <= 5:
            bloques.append(f"ACTIVIDADES DE {tipo_serv.upper()}:")
            for item in items_limpios:
                bloques.append(f"- {item}.")
        else:
            pasos_numerados = " ".join(f"({i + 1}) {item}." for i, item in enumerate(items_limpios))
            bloques.append(f"PROTOCOLO DE {tipo_serv.upper()}: {pasos_numerados}")

    if notas and notas.strip():
        bloques.append(f"OBSERVACIONES Y ESTADO FINAL: {notas.strip().rstrip('.')}.")

    return "\n".join(bloques)


# --- FUNCIÓN ROBUSTA PARA MARCAR MODALIDAD (PRESENCIAL / TELEFÓNICA / VIRTUAL) ---
def aplicar_modalidad_pdf(page, modalidad_elegida):
    if "/Annots" not in page:
        return "/2"

    widgets_opcion2 = []
    for annot in page["/Annots"]:
        obj = annot.get_object()
        nombre = str(obj.get("/T", ""))
        parent = obj.get("/Parent")
        nombre_parent = str(parent.get_object().get("/T", "")) if parent else ""

        if nombre == "Botón de opción 2" or nombre_parent == "Botón de opción 2":
            rect = obj.get("/Rect", [0, 0, 0, 0])
            x0 = float(rect[0])
            estado_on = "/Yes"
            if "/AP" in obj and "/N" in obj["/AP"]:
                estados_n = list(obj["/AP"]["/N"].get_object().keys())
                for est in estados_n:
                    if str(est) != "/Off":
                        estado_on = str(est)
                        break
            widgets_opcion2.append((x0, obj, estado_on))

    widgets_opcion2.sort(key=lambda item: item[0])
    indice_objetivo = {"Presencial": 0, "Telefónica": 1, "Virtual": 2}.get(modalidad_elegida, 0)
    valor_grupo = "/Off"

    for idx, (_, obj_widget, estado_on) in enumerate(widgets_opcion2):
        if idx == indice_objetivo:
            obj_widget[NameObject("/AS")] = NameObject(estado_on)
            obj_widget[NameObject("/V")] = NameObject(estado_on)
            valor_grupo = estado_on
            if "/Parent" in obj_widget:
                obj_widget["/Parent"].get_object()[NameObject("/V")] = NameObject(estado_on)
        else:
            obj_widget[NameObject("/AS")] = NameObject("/Off")

    return valor_grupo


# --- OBTENER API KEY SEGURA ---
def obtener_api_key_secreta():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""


# --- BARRA LATERAL: CONFIGURACIÓN, GESTOR DE EQUIPOS Y CHECKLIST INTERACTIVO ---
with st.sidebar:
    st.header("⚙️ Configuración IA")
    api_key_secreta = obtener_api_key_secreta()
    api_key = st.text_input(
        "API Key de Gemini",
        value=api_key_secreta,
        type="password",
        placeholder="Pega tu llave aquí..."
    )

    st.divider()
    st.header("🏥 Gestión y Selección de Equipos")

    with st.expander("➕ Registrar nuevo equipo y protocolos",
                     expanded=(len(st.session_state["catalogo_equipos"]) == 0)):
        nuevo_tipo_eq = st.text_input(
            "Tipo de equipo (va al reporte):",
            placeholder="Ej: Analizador de Hematologia"
        )
        nueva_marca_eq = st.text_input("Marca:", placeholder="Ej: DIRUI")
        nuevo_modelo_eq = st.text_input("Modelo:", placeholder="Ej: BF-6800")
        proto_prev_txt = st.text_area(
            "Protocolo Mantenimiento Preventivo (una actividad por línea):",
            placeholder="Limpieza de camaras de conteo\nLavado de valvula rotativa\nConteo de fondo (Background)",
            height=95
        )
        proto_corr_txt = st.text_area(
            "Protocolo Mantenimiento Correctivo (una actividad por línea):",
            placeholder="Revision de alarmas hidraulicas\nPurga de lineas y sensores\nPrueba de control de calidad",
            height=95
        )

        if st.button("💾 Guardar equipo en catálogo", use_container_width=True):
            if nuevo_tipo_eq.strip() and (nueva_marca_eq.strip() or nuevo_modelo_eq.strip()):
                clave_eq = f"{nueva_marca_eq.strip()} {nuevo_modelo_eq.strip()} ({nuevo_tipo_eq.strip()})".strip()
                lista_prev = [l.strip() for l in proto_prev_txt.split("\n") if l.strip()]
                lista_corr = [l.strip() for l in proto_corr_txt.split("\n") if l.strip()]

                existente = st.session_state["catalogo_equipos"].get(clave_eq, {})
                st.session_state["catalogo_equipos"][clave_eq] = {
                    "tipo_equipo": nuevo_tipo_eq.strip(),
                    "marca": nueva_marca_eq.strip(),
                    "modelo": nuevo_modelo_eq.strip(),
                    "preventivo": lista_prev,
                    "correctivo": lista_corr,
                    "repuestos": existente.get("repuestos", {}),
                    "manuales": existente.get("manuales", [])
                }
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.success(f"Equipo '{clave_eq}' guardado.")
                st.rerun()
            else:
                st.warning("Ingresa al menos el Tipo de equipo y la Marca o Modelo.")

    lista_equipos = list(st.session_state["catalogo_equipos"].keys())
    actividades_seleccionadas = []

    if lista_equipos:
        equipo_actual_key = st.selectbox("Selecciona equipo para el reporte:", lista_equipos)
        info_equipo = st.session_state["catalogo_equipos"][equipo_actual_key]

        with st.expander(f"🔩 Agregar repuestos a {info_equipo['modelo'] or info_equipo['tipo_equipo']}"):
            r_ref = st.text_input("Referencia de parte:", placeholder="Ej: DR 2019960", key="side_rep_ref")
            r_desc = st.text_input("Descripción del repuesto:", placeholder="Ej: Lampara Halogena 12V",
                                   key="side_rep_desc")
            if st.button("➕ Añadir repuesto al equipo", use_container_width=True):
                if r_ref.strip() and r_desc.strip():
                    etiqueta_rep = f"{r_ref.strip()} - {r_desc.strip()}"
                    st.session_state["catalogo_equipos"][equipo_actual_key]["repuestos"][etiqueta_rep] = [
                        r_ref.strip(),
                        r_desc.strip()
                    ]
                    guardar_catalogo(st.session_state["catalogo_equipos"])
                    st.success("Repuesto vinculado al equipo.")
                    st.rerun()
                else:
                    st.warning("Escribe referencia y descripción.")

        st.divider()
        st.header(f"📋 Protocolo: {info_equipo['marca']} {info_equipo['modelo']}")
        tipo_servicio = st.selectbox(
            "Tipo de servicio",
            [
                "Mantenimiento Preventivo",
                "Mantenimiento Correctivo",
                "Mantenimiento Predictivo",
                "Instalación",
                "Acondicionamiento",
                "Aplicaciones",
                "Visita de seguimiento",
                "Otro"
            ]
        )
        cual_otro = ""
        if tipo_servicio == "Otro":
            cual_otro = st.text_input("Especifique cuál servicio:")

        if tipo_servicio == "Mantenimiento Correctivo":
            protocolo_activo = info_equipo.get("correctivo", [])
        else:
            protocolo_activo = info_equipo.get("preventivo", [])

        titulo_banner = info_equipo["modelo"] if info_equipo["modelo"] else info_equipo["tipo_equipo"]
        if protocolo_activo:
            st.markdown(f"**Selecciona las actividades ejecutadas ({titulo_banner}):**")
            for idx_act, paso in enumerate(protocolo_activo):
                marcado = st.checkbox(
                    paso,
                    value=True,
                    key=f"chk_proto_{equipo_actual_key}_{tipo_servicio}_{idx_act}"
                )
                if marcado:
                    actividades_seleccionadas.append(paso)
        else:
            st.caption("Este equipo aún no tiene actividades registradas para este tipo de servicio.")

        with st.expander("✏️ Editar protocolos de este equipo"):
            edit_prev = st.text_area(
                "Preventivo (una por línea):",
                value="\n".join(info_equipo.get("preventivo", [])),
                height=85,
                key=f"edit_prev_{equipo_actual_key}"
            )
            edit_corr = st.text_area(
                "Correctivo (una por línea):",
                value="\n".join(info_equipo.get("correctivo", [])),
                height=85,
                key=f"edit_corr_{equipo_actual_key}"
            )
            col_upd, col_del = st.columns(2)
            if col_upd.button("Actualizar", use_container_width=True):
                st.session_state["catalogo_equipos"][equipo_actual_key]["preventivo"] = [
                    l.strip() for l in edit_prev.split("\n") if l.strip()
                ]
                st.session_state["catalogo_equipos"][equipo_actual_key]["correctivo"] = [
                    l.strip() for l in edit_corr.split("\n") if l.strip()
                ]
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.rerun()
            if col_del.button("Eliminar equipo", use_container_width=True):
                del st.session_state["catalogo_equipos"][equipo_actual_key]
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.rerun()
    else:
        equipo_actual_key = None
        info_equipo = {
            "tipo_equipo": "",
            "marca": "",
            "modelo": "",
            "preventivo": [],
            "correctivo": [],
            "repuestos": {},
            "manuales": []
        }
        protocolo_activo = []
        st.info("👈 Crea tu primer equipo arriba para cargar su tipo, protocolos, manuales y repuestos.")
        tipo_servicio = st.selectbox(
            "Tipo de servicio",
            [
                "Mantenimiento Preventivo",
                "Mantenimiento Correctivo",
                "Mantenimiento Predictivo",
                "Instalación",
                "Acondicionamiento",
                "Aplicaciones",
                "Visita de seguimiento",
                "Otro"
            ]
        )
        cual_otro = st.text_input("Especifique cuál servicio:") if tipo_servicio == "Otro" else ""

# --- FORMULARIO PRINCIPAL EN PESTAÑAS ---
tab1, tab2, tab3, tab4 = st.tabs([
    "1️⃣ Cliente y Equipo",
    "2️⃣ Diagnóstico e IA",
    "3️⃣ Repuestos y Cierre",
    "4️⃣ Troubleshooting y Manuales IA"
])

with tab1:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Encabezado y Cliente")
        num_reporte = st.text_input("Reporte N° (máx 7 caracteres)", value="26-001")
        orden_servicio = st.text_input("Orden de servicio N°", value="OS-1045")
        cliente_nombre = st.text_input("Nombre del cliente / Institución", value="")
        cliente_contacto = st.text_input("Contacto (Bacteriólogo/Coordinador)", value="")
        cliente_direccion = st.text_input("Dirección", value="")
        c_tel, c_ciu = st.columns(2)
        cliente_tel = c_tel.text_input("Teléfono", value="")
        cliente_ciudad = c_ciu.text_input("Ciudad", value="")
        cliente_email = st.text_input("E-mail", value="")

    with col2:
        st.subheader("Información del Equipo y Tiempos")
        key_suffix = equipo_actual_key if equipo_actual_key else "sin_equipo"
        eq_desc = st.text_input(
            "Descripción / Tipo de equipo (importado al reporte)",
            value=info_equipo["tipo_equipo"],
            key=f"desc_{key_suffix}"
        )
        eq_marca = st.text_input(
            "Marca",
            value=info_equipo["marca"],
            key=f"marca_{key_suffix}"
        )
        eq_modelo = st.text_input(
            "Modelo",
            value=info_equipo["modelo"],
            key=f"modelo_{key_suffix}"
        )
        eq_sn = st.text_input("S/N (Serie)", value="")
        c_sw, c_fw = st.columns(2)
        eq_sw = c_sw.text_input("Versión SW", value="")
        eq_fw = c_fw.text_input("Versión FW", value="")

        modalidad = st.radio("Modalidad de atención", ["Presencial", "Telefónica", "Virtual"], horizontal=True)

        f1, f2, f3 = st.columns(3)
        fecha_sol = f1.text_input("Fecha solicitud", value=datetime.now().strftime("%d/%m/%y"))
        hora_sol = f1.text_input("Hora solicitud", value="08:00")
        fecha_ini = f2.text_input("Fecha inicio", value=datetime.now().strftime("%d/%m/%y"))
        hora_ini = f2.text_input("Hora inicio", value="09:00")
        fecha_fin = f3.text_input("Fecha finalización", value=datetime.now().strftime("%d/%m/%y"))
        hora_fin = f3.text_input("Hora finalización", value="11:30")

with tab2:
    st.subheader("Asistente de Redacción Técnica (NLP)")
    motivo_raw = st.text_area(
        "Motivo del servicio o falla reportada por el laboratorio:",
        value=st.session_state.get("motivo_desde_trouble", ""),
        placeholder="Describe el motivo de la visita o falla reportada...",
        height=70
    )
    notas_ingeniero = st.text_area(
        "Notas adicionales del ingeniero en campo:",
        value=st.session_state.get("notas_desde_trouble", ""),
        placeholder="Escribe hallazgos adicionales o mediciones realizadas...",
        height=100
    )

    # Construcción limpia y estructurada sin puntos y comas desordenados
    texto_protocolo_importado = construir_texto_organizado(
        tipo_servicio,
        actividades_seleccionadas,
        notas_ingeniero
    )

    if st.button("✨ Estandarizar Reporte con Inteligencia Artificial", type="primary"):
        resumen_protocolo = (
            "\n".join(f"- {act.strip().rstrip(';')}" for act in actividades_seleccionadas)
            if actividades_seleccionadas
            else "- Inspeccion y verificacion tecnica general"
        )

        def aplicar_respaldo_local():
            st.session_state["motivo_std"] = (
                f"Solicitud de {tipo_servicio.lower()} para {eq_desc} {eq_marca} {eq_modelo}: {motivo_raw[:120]}".strip()
            )
            st.session_state["trabajo_std"] = construir_texto_organizado(
                tipo_servicio,
                actividades_seleccionadas,
                notas_ingeniero,
                motivo=motivo_raw
            )
            st.session_state["pendientes_std"] = (
                "Continuar monitoreo de control de calidad interno diario. Equipo operativo."
            )

        if not api_key:
            st.info("Modo local activado. Se exportaron las actividades marcadas con formato estructurado.")
            aplicar_respaldo_local()
        else:
            try:
                prompt = f"""
                Eres un Ingeniero Biomedico Senior especialista en laboratorio clinico (Labcare de Colombia).
                Redacta un reporte tecnico formal y muy bien organizado para el formato PS-F 019 del equipo:
- Tipo de equipo: {eq_desc}
- Marca: {eq_marca}
- Modelo: {eq_modelo}
- Tipo de servicio: {tipo_servicio}

                IMPORTANTE: Debes incorporar obligatoriamente en la seccion de TRABAJO_REALIZADO unicamente estas actividades seleccionadas del protocolo:
                {resumen_protocolo}

                Motivo reportado: {motivo_raw}
                Notas adicionales del ingeniero: {notas_ingeniero}

                Reglas estrictas de formato:
                - NO uses tildes ni caracteres especiales, escribe en espanol claro y tecnico.
                - NO uses puntos y comas para pegar oraciones largas; separa cada bloque con salto de linea.
                - Estructura TRABAJO_REALIZADO en 3 lineas claras:
                  1. HALLAZGO: (descripcion breve y concreta)
                  2. ACCION TOMADA: (actividades ejecutadas bien redactadas y fluidas)
                  3. VERIFICACION: (pruebas funcionales, calibracion/controles y estado operativo)
                Responde ESTRICTAMENTE con este formato separado por '|||':
                MOTIVO_ESTANDARIZADO (maximo 210 caracteres, 1 o 2 lineas)
                |||
                TRABAJO_REALIZADO (maximo 1250 caracteres, sin asteriscos ni markdown)
                |||
                PENDIENTES_RECOMENDACIONES (maximo 300 caracteres, sin asteriscos ni markdown)
                """
                texto_resp, modelo_usado = consultar_gemini_con_respaldo(api_key, [prompt])
                partes = texto_resp.split("|||")
                if len(partes) == 3:
                    st.session_state["motivo_std"] = partes[0].strip()
                    st.session_state["trabajo_std"] = partes[1].strip()
                    st.session_state["pendientes_std"] = partes[2].strip()
                    st.success(f"✅ Reporte generado por IA ({modelo_usado}) con formato estructurado.")
                else:
                    st.session_state["trabajo_std"] = texto_resp.strip()
            except Exception as err_ia:
                st.warning(f"No se pudo conectar con Gemini ({err_ia}). Se aplicó el formato técnico local.")
                aplicar_respaldo_local()

    firma_seleccion = "|".join(actividades_seleccionadas) + f"||{tipo_servicio}||{notas_ingeniero}"
    if st.session_state.get("ultima_firma_seleccion") != firma_seleccion:
        st.session_state["ultima_firma_seleccion"] = firma_seleccion
        if "trabajo_std" in st.session_state:
            del st.session_state["trabajo_std"]

    motivo_final = st.text_area(
        "Motivo del servicio (va al PDF - 2 renglones):",
        value=st.session_state.get("motivo_std", motivo_raw),
        height=68
    )
    trabajo_final = st.text_area(
        "Trabajo realizado / Acción tomada (va al PDF - 12 renglones):",
        value=st.session_state.get("trabajo_std", texto_protocolo_importado),
        height=200
    )
    pendientes_final = st.text_area(
        "Actividades pendientes y/o recomendaciones (va al PDF - 3 renglones):",
        value=st.session_state.get("pendientes_std", "Equipo operativo. Realizar control de calidad previo a rutina."),
        height=80
    )

with tab3:
    st.subheader(f"Partes Reemplazadas ({eq_marca} {eq_modelo} - 6 filas)")

    catalogo_repuestos_equipo = {"Ninguno": ("", "")}
    for etiq, par in info_equipo.get("repuestos", {}).items():
        catalogo_repuestos_equipo[etiq] = (par[0], par[1])

    if len(catalogo_repuestos_equipo) == 1:
        st.info(
            "Este equipo aún no tiene repuestos registrados. Puedes agregarlos en el panel izquierdo (`🔩 Agregar repuestos`) o ingresar uno rápido aquí abajo."
        )

    if equipo_actual_key:
        with st.expander("➕ Ingresar nuevo repuesto al listado de este equipo"):
            c_r1, c_r2, c_r3 = st.columns([1.2, 2.5, 1])
            ref_rapida = c_r1.text_input("Ref. de parte", key="tab3_ref")
            desc_rapida = c_r2.text_input("Descripción", key="tab3_desc")
            if c_r3.button("Guardar en equipo", use_container_width=True):
                if ref_rapida.strip() and desc_rapida.strip():
                    etiq_nueva = f"{ref_rapida.strip()} - {desc_rapida.strip()}"
                    st.session_state["catalogo_equipos"][equipo_actual_key]["repuestos"][etiq_nueva] = [
                        ref_rapida.strip(),
                        desc_rapida.strip()
                    ]
                    guardar_catalogo(st.session_state["catalogo_equipos"])
                    st.rerun()

    opciones_rep = list(catalogo_repuestos_equipo.keys())
    repuestos_elegidos = []

    for i in range(6):
        c_rep, c_cant = st.columns([3, 1])
        sel = c_rep.selectbox(
            f"Repuesto instalado {i + 1}",
            opciones_rep,
            index=0,
            key=f"rep_sel_{key_suffix}_{i}"
        )
        cant = c_cant.number_input(
            f"Cantidad {i + 1}",
            min_value=0,
            max_value=50,
            value=0,
            key=f"rep_cant_{key_suffix}_{i}"
        )
        repuestos_elegidos.append((sel, cant))

    st.divider()
    st.subheader("Verificación Obligatoria de Cierre")
    c_izq, c_der = st.columns(2)
    with c_izq:
        chk_limpio = st.checkbox("¿El equipo queda limpio?", value=True)
        chk_satisfaccion = st.checkbox("¿Se recibe a satisfacción el trabajo?", value=True)
        resp_usuario = st.text_input("Nombre responsable (Laboratorio)", value=cliente_contacto)
    with c_der:
        chk_aplicaciones = st.checkbox("¿Se solicita soporte técnico de aplicaciones?", value=False)
        chk_calidad = st.checkbox("¿Se solicita soporte técnico de control de calidad?", value=False)
        chk_funcionando = st.checkbox("¿El equipo queda funcionando correctamente?", value=True)
        resp_ingeniero = st.text_input("Nombre ingeniero(a) Labcare", value="Leonardo Leal")

    if st.button("📄 Generar Reporte Oficial PS-F 019 (PDF)", type="primary"):
        if not chk_funcionando or not chk_limpio:
            st.error(
                "⚠️ Bloqueo de calidad: Debes confirmar que el equipo queda limpio y funcionando correctamente antes de cerrar el reporte."
            )
        else:
            try:
                reader = PdfReader("PS- F 019-Reporte Soporte Técnico de Ingeniería V8.pdf")
                writer = PdfWriter()
                writer.append(reader)

                cuadros_inferiores = []
                annots_pagina = writer.pages[0].get("/Annots", [])
                for annot in annots_pagina:
                    obj = annot.get_object()
                    nombre_campo = str(obj.get("/T", ""))
                    rect = obj.get("/Rect", [0, 0, 0, 0])
                    x0, y0, x1, y1 = [float(v) for v in rect]
                    if y0 < 180 and (x1 - x0) < 25 and nombre_campo.startswith("Campo de texto"):
                        cuadros_inferiores.append((x0, y0, nombre_campo))

                nombres_casillas_sino = {c[2] for c in cuadros_inferiores}
                campos_cuerpo_largo = {f"Campo de texto {n}" for n in range(60, 77)}

                for page in writer.pages:
                    if "/Annots" in page:
                        for annot in page["/Annots"]:
                            obj = annot.get_object()
                            nombre_campo = str(obj.get("/T", ""))
                            if "/Ff" in obj:
                                flags = int(obj["/Ff"])
                                if flags & 8192:
                                    obj[NameObject("/Ff")] = NumberObject(flags & ~8192)
                            if "/DA" in obj:
                                if nombre_campo in nombres_casillas_sino:
                                    obj[NameObject("/DA")] = TextStringObject("/Helv 6.5 Tf 0 g")
                                elif nombre_campo in campos_cuerpo_largo:
                                    obj[NameObject("/DA")] = TextStringObject("/Helv 8.0 Tf 0 g")
                                else:
                                    obj[NameObject("/DA")] = TextStringObject("/Helv 8.5 Tf 0 g")

                # Ancho calibrado a 122 caracteres para cubrir todo el renglón en /Helv 8.0 Tf
                lineas_motivo = dividir_en_lineas(motivo_final, ancho_max=122, num_lineas=2)
                lineas_trabajo = dividir_en_lineas(trabajo_final, ancho_max=122, num_lineas=12)
                lineas_pendientes = dividir_en_lineas(pendientes_final, ancho_max=122, num_lineas=3)

                valor_modalidad_pdf = aplicar_modalidad_pdf(writer.pages[0], modalidad)

                campos_repuestos_pdf = [
                    ("Campo de texto 25", "Campo de texto 31", "Campo de texto 37"),
                    ("Campo de texto 26", "Campo de texto 34", "Campo de texto 40"),
                    ("Campo de texto 27", "Campo de texto 32", "Campo de texto 38"),
                    ("Campo de texto 28", "Campo de texto 35", "Campo de texto 41"),
                    ("Campo de texto 29", "Campo de texto 33", "Campo de texto 39"),
                    ("Campo de texto 30", "Campo de texto 36", "Campo de texto 42"),
                ]

                datos_pdf = {
                    "Campo de texto 1": limpiar_texto_pdf(num_reporte),
                    "Campo de texto 2": limpiar_texto_pdf(orden_servicio),
                    "Campo de texto 3": limpiar_texto_pdf(cliente_nombre),
                    "Campo de texto 4": limpiar_texto_pdf(cliente_contacto),
                    "Campo de texto 5": limpiar_texto_pdf(cliente_direccion),
                    "Campo de texto 12": limpiar_texto_pdf(cliente_tel),
                    "Campo de texto 13": limpiar_texto_pdf(cliente_ciudad),
                    "Campo de texto 14": limpiar_texto_pdf(cliente_email),
                    "Campo de texto 6": limpiar_texto_pdf(eq_desc),
                    "Campo de texto 7": limpiar_texto_pdf(eq_marca),
                    "Campo de texto 8": limpiar_texto_pdf(eq_modelo),
                    "Campo de texto 9": limpiar_texto_pdf(eq_sn),
                    "Campo de texto 10": limpiar_texto_pdf(eq_sw),
                    "Campo de texto 11": limpiar_texto_pdf(eq_fw),
                    "Cuadro combinado 1": limpiar_texto_pdf(tipo_servicio),
                    "Campo de texto 59": limpiar_texto_pdf(cual_otro),
                    "Botón de opción 2": valor_modalidad_pdf,
                    "Campo de texto 18": limpiar_texto_pdf(fecha_sol),
                    "Campo de texto 19": limpiar_texto_pdf(hora_sol),
                    "Campo de texto 58": limpiar_texto_pdf(fecha_ini),
                    "Campo de texto 57": limpiar_texto_pdf(hora_ini),
                    "Campo de texto 20": limpiar_texto_pdf(fecha_fin),
                    "Campo de texto 21": limpiar_texto_pdf(hora_fin),
                    "Campo de texto 75": lineas_motivo[0],
                    "Campo de texto 76": lineas_motivo[1],
                    "Campo de texto 63": lineas_trabajo[0],
                    "Campo de texto 64": lineas_trabajo[1],
                    "Campo de texto 65": lineas_trabajo[2],
                    "Campo de texto 66": lineas_trabajo[3],
                    "Campo de texto 67": lineas_trabajo[4],
                    "Campo de texto 68": lineas_trabajo[5],
                    "Campo de texto 69": lineas_trabajo[6],
                    "Campo de texto 70": lineas_trabajo[7],
                    "Campo de texto 71": lineas_trabajo[8],
                    "Campo de texto 72": lineas_trabajo[9],
                    "Campo de texto 73": lineas_trabajo[10],
                    "Campo de texto 74": lineas_trabajo[11],
                    "Campo de texto 60": lineas_pendientes[0],
                    "Campo de texto 61": lineas_pendientes[1],
                    "Campo de texto 62": lineas_pendientes[2],
                    "Campo de texto 43": limpiar_texto_pdf(resp_usuario),
                    "Campo de texto 44": limpiar_texto_pdf(resp_ingeniero),
                }

                for idx, (sel, cant) in enumerate(repuestos_elegidos):
                    ref, desc = catalogo_repuestos_equipo[sel]
                    c_ref, c_desc, c_cant = campos_repuestos_pdf[idx]
                    if cant > 0 and ref:
                        datos_pdf[c_ref] = limpiar_texto_pdf(ref)
                        datos_pdf[c_desc] = limpiar_texto_pdf(desc)
                        datos_pdf[c_cant] = str(cant)
                    else:
                        datos_pdf[c_ref] = ""
                        datos_pdf[c_desc] = ""
                        datos_pdf[c_cant] = ""

                izq = sorted([c for c in cuadros_inferiores if c[0] < 300], key=lambda c: (-round(c[1] / 5), c[0]))
                der = sorted([c for c in cuadros_inferiores if c[0] >= 300], key=lambda c: (-round(c[1] / 5), c[0]))

                if len(izq) == 4:
                    datos_pdf[izq[0][2]] = "X" if chk_limpio else ""
                    datos_pdf[izq[1][2]] = "" if chk_limpio else "X"
                    datos_pdf[izq[3][2]] = "X" if chk_satisfaccion else ""
                    datos_pdf[izq[2][2]] = "" if chk_satisfaccion else "X"

                if len(der) == 6:
                    datos_pdf[der[0][2]] = "X" if chk_aplicaciones else ""
                    datos_pdf[der[1][2]] = "" if chk_aplicaciones else "X"
                    datos_pdf[der[2][2]] = "X" if chk_calidad else ""
                    datos_pdf[der[3][2]] = "" if chk_calidad else "X"
                    datos_pdf[der[4][2]] = "X" if chk_funcionando else ""
                    datos_pdf[der[5][2]] = "" if chk_funcionando else "X"

                writer.update_page_form_field_values(writer.pages[0], datos_pdf, auto_regenerate=False)
                aplicar_modalidad_pdf(writer.pages[0], modalidad)

                buffer_pdf = io.BytesIO()
                writer.write(buffer_pdf)
                buffer_pdf.seek(0)

                st.success(f"🎉 ¡Reporte PS-F 019 generado exitosamente para {eq_desc} {eq_marca} {eq_modelo}!")
                st.download_button(
                    label="⬇️ Descargar Reporte PS-F 019 Diligenciado",
                    data=buffer_pdf,
                    file_name=f"PS-F019_{eq_modelo or 'Equipo'}_{num_reporte}.pdf",
                    mime="application/pdf"
                )
            except Exception as e:
                st.error(f"Error al generar el PDF: {e}")

# --- PESTAÑA 4: TROUBLESHOOTING MULTIMODAL Y GESTIÓN DE MANUALES ---
with tab4:
    st.subheader(f"🛠️ Troubleshooting Asistido por IA — {eq_marca} {eq_modelo}")
    st.caption(
        "Carga los manuales de servicio o usuario del equipo y consulta códigos de error, síntomas o capturas de pantalla."
    )

    col_man, col_diag = st.columns([1.1, 1.9])

    with col_man:
        st.markdown("#### 📚 Base Documental del Equipo")
        manuales_guardados = info_equipo.get("manuales", [])

        if manuales_guardados:
            st.success(f"Manuales vinculados ({len(manuales_guardados)}):")
            for m_ruta in manuales_guardados:
                st.markdown(f"- 📄 `{os.path.basename(m_ruta)}`")
        else:
            st.info("Aún no hay manuales cargados para este equipo.")

        archivos_subidos = st.file_uploader(
            "Subir Manual de Servicio o Usuario (PDF / TXT)",
            type=["pdf", "txt"],
            accept_multiple_files=True,
            key=f"uploader_manual_{key_suffix}"
        )

        if st.button("📥 Guardar manuales en el equipo", use_container_width=True):
            if not equipo_actual_key:
                st.warning("Primero registra o selecciona un equipo en el panel izquierdo.")
            elif archivos_subidos:
                lista_rutas = st.session_state["catalogo_equipos"][equipo_actual_key].setdefault("manuales", [])
                for arch in archivos_subidos:
                    ruta_destino = os.path.join(CARPETA_MANUALES, arch.name)
                    with open(ruta_destino, "wb") as f_out:
                        f_out.write(arch.getbuffer())
                    if ruta_destino not in lista_rutas:
                        lista_rutas.append(ruta_destino)
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.success("✅ Manuales guardados y vinculados al equipo.")
                st.rerun()
            else:
                st.warning("Selecciona al menos un archivo PDF o TXT.")

    with col_diag:
        st.markdown("#### 🔍 Consulta de Falla, Código o Captura de Pantalla")
        codigo_error_input = st.text_input(
            "Código de error / Alarma (opcional):",
            placeholder="Ej: E-042, Absorbance Low, Sample Probe Clog..."
        )
        descripcion_falla_input = st.text_area(
            "Describe el síntoma observado en el analizador:",
            placeholder="Ej: El equipo detiene la corrida al aspirar reactivo R2 y muestra alerta de burbujas en pantalla...",
            height=90
        )
        captura_error = st.file_uploader(
            "Subir captura de pantalla o foto de la alarma (PNG / JPG):",
            type=["png", "jpg", "jpeg"],
            key=f"captura_error_{key_suffix}"
        )

        if captura_error is not None:
            st.image(captura_error, caption="Captura adjunta para análisis", width=320)

        if st.button("🧠 Analizar Falla y Buscar Solución (Troubleshooting)", type="primary"):
            if not codigo_error_input.strip() and not descripcion_falla_input.strip() and captura_error is None:
                st.warning("Ingresa un código de error, una descripción del síntoma o sube una captura de pantalla.")
            else:
                consulta_total = f"{codigo_error_input} {descripcion_falla_input}".strip()
                contexto_manual = buscar_en_manuales(manuales_guardados, consulta_total)

                if not api_key:
                    st.warning(
                        "Ingresa tu API Key de Gemini en el panel izquierdo para analizar imágenes y manuales con IA.")
                    if contexto_manual:
                        st.session_state["resultado_troubleshooting"] = (
                            f"### Coincidencias encontradas en tus manuales locales:\n\n{contexto_manual[:3500]}"
                        )
                else:
                    try:
                        prompt_trouble = f"""
                        Eres un Especialista Senior de Soporte Tecnico Biomedico de Labcare de Colombia.
                        Analiza la siguiente falla reportada para el equipo:
- Tipo: {eq_desc}
- Marca: {eq_marca}
- Modelo: {eq_modelo}
- Codigo de error ingresado: {codigo_error_input or 'No especificado'}
- Sintoma descrito: {descripcion_falla_input or 'Ver captura adjunta'}

                        Extractos relevantes de los manuales de servicio/usuario cargados:
                        {contexto_manual if contexto_manual else 'No se encontraron fragmentos textuales; usa tu conocimiento tecnico oficial del fabricante.'}

                        Entrega una guia practica de Troubleshooting estructurada en español claro:
1. **Interpretacion del Error / Alarma** (que significa y que subsistema involucra).
2. **Causas Raiz Mas Probables** (ordenadas de mayor a menor frecuencia).
3. **Pasos de Verificacion y Solucion en Campo** (lista numerada paso a paso para el ingeniero).
4. **Repuestos o Consumibles a Verificar**.
                        """
                        contenidos_ia = [prompt_trouble]
                        if captura_error is not None:
                            imagen_bytes = captura_error.getvalue()
                            mime_img = captura_error.type or "image/png"
                            contenidos_ia.append(
                                types.Part.from_bytes(data=imagen_bytes, mime_type=mime_img)
                            )

                        with st.spinner("Analizando manuales, códigos e imagen..."):
                            texto_ia, modelo_usado = consultar_gemini_con_respaldo(api_key, contenidos_ia)
                            st.session_state["resultado_troubleshooting"] = texto_ia
                            st.caption(f"Análisis generado con `{modelo_usado}`")
                    except Exception as err_ia:
                        if "429" in str(err_ia):
                            st.warning(
                                "Cuota diaria gratuita de Gemini alcanzada (20 req/día). Mostrando resultados directos de tus manuales locales:"
                            )
                        else:
                            st.warning(f"No se pudo conectar con Gemini ({err_ia}). Mostrando respaldo local:")

                        guia_local = (
                            f"### Diagnóstico Local Preliminar — {eq_marca} {eq_modelo}\n"
                            f"- **Consulta:** `{consulta_total or 'Captura adjunta'}`\n"
                            f"- **Verificación recomendada:** Revisar alimentación, sensores, líneas hidráulicas/neumáticas y ejecutar autodiagnóstico del subsistema afectado.\n\n"
                        )
                        if contexto_manual:
                            guia_local += f"#### Extractos encontrados en tus manuales:\n{contexto_manual[:3500]}"
                        else:
                            guia_local += "_No hay manuales vinculados o no hubo coincidencias exactas. Recuerda presionar **📥 Guardar manuales en el equipo** tras subir el PDF._"
                        st.session_state["resultado_troubleshooting"] = guia_local

        if "resultado_troubleshooting" in st.session_state:
            st.divider()
            st.markdown("### 📋 Guía de Solución Sugerida")
            st.markdown(st.session_state["resultado_troubleshooting"])

            if st.button("📥 Enviar diagnóstico a Pestaña 2 (Reporte PS-F 019)"):
                resumen_falla = f"Alarma/Error: {codigo_error_input}. {descripcion_falla_input}".strip()
                st.session_state["motivo_desde_trouble"] = resumen_falla
                st.session_state["notas_desde_trouble"] = (
                    f"Diagnostico y troubleshooting aplicado segun manual tecnico: {st.session_state['resultado_troubleshooting'][:450]}"
                )
                st.success("✅ Diagnóstico transferido a la Pestaña 2 (`2️⃣ Diagnóstico e IA`).")        color: white;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #137672;
        border-color: #137672;
    }
    /* Línea y texto activo de las pestañas */
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #19938E !important;
        border-bottom-color: #19938E !important;
    }
    /* Encabezado institucional */
    .titulo-labcare {
        color: #19938E;
        font-size: 1.85rem;
        font-weight: 700;
        margin-bottom: 0.2rem;
        line-height: 1.25;
    }
    .subtitulo-labcare {
        color: #5A6A6E;
        font-size: 0.96rem;
        margin-top: 0;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# --- ENCABEZADO CON LOGO VERTICAL DE LABCARE ---
col_logo, col_titulo = st.columns([0.85, 5.15], vertical_alignment="center")

with col_logo:
    if os.path.exists(ARCHIVO_LOGO):
        st.image(ARCHIVO_LOGO, width=105)
    else:
        st.markdown("<h3 style='color:#19938E; margin:0; text-align:center;'>Labcare</h3>", unsafe_allow_html=True)

with col_titulo:
    st.markdown(
        '<div class="titulo-labcare">Labcare Ingeniería Biomédica | Gestión Inteligente de Soporte</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<p class="subtitulo-labcare">Automatización documental con IA, troubleshooting asistido y formato oficial PS-F 019 (V8)</p>',
        unsafe_allow_html=True
    )

st.divider()


# --- FUNCIONES DE PERSISTENCIA PARA EQUIPOS, PROTOCOLOS Y REPUESTOS ---
def cargar_catalogo():
    if os.path.exists(ARCHIVO_CATALOGO):
        try:
            with open(ARCHIVO_CATALOGO, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def guardar_catalogo(catalogo):
    with open(ARCHIVO_CATALOGO, "w", encoding="utf-8") as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=2)


if "catalogo_equipos" not in st.session_state:
    st.session_state["catalogo_equipos"] = cargar_catalogo()


# --- FUNCIÓN PARA EXTRAER TEXTO RELEVANTE DE MANUALES PDF/TXT ---
def buscar_en_manuales(rutas_manuales, consulta, max_caracteres=14000):
    if not rutas_manuales:
        return ""
    palabras_clave = [p.lower() for p in consulta.split() if len(p) >= 3]
    fragmentos_relevantes = []
    fragmentos_generales = []

    for ruta in rutas_manuales:
        if not os.path.exists(ruta):
            continue
        nombre_doc = os.path.basename(ruta)
        try:
            if ruta.lower().endswith(".pdf"):
                reader = PdfReader(ruta)
                for idx_pag, page in enumerate(reader.pages):
                    texto_pag = page.extract_text() or ""
                    if not texto_pag.strip():
                        continue
                    texto_lower = texto_pag.lower()
                    if any(pk in texto_lower for pk in palabras_clave):
                        fragmentos_relevantes.append(
                            f"[{nombre_doc} - Pag. {idx_pag + 1}]:\n{texto_pag[:1800]}"
                        )
                    elif len(fragmentos_generales) < 3:
                        fragmentos_generales.append(
                            f"[{nombre_doc} - Pag. {idx_pag + 1}]:\n{texto_pag[:1200]}"
                        )
            else:
                with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
                    contenido = f.read()
                    fragmentos_relevantes.append(f"[{nombre_doc}]:\n{contenido[:6000]}")
        except Exception:
            continue

    resultado = "\n\n".join(fragmentos_relevantes if fragmentos_relevantes else fragmentos_generales)
    return resultado[:max_caracteres]


# --- FUNCIÓN DE CONSULTA A GEMINI CON ROTACIÓN AUTOMÁTICA ENTRE MODELOS ---
def consultar_gemini_con_respaldo(api_key, contenidos):
    modelos = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    client = genai.Client(api_key=api_key)
    ultimo_error = None
    for nombre_modelo in modelos:
        try:
            resp = client.models.generate_content(
                model=nombre_modelo,
                contents=contenidos
            )
            return resp.text, nombre_modelo
        except Exception as e:
            ultimo_error = e
            if "429" in str(e) or "404" in str(e):
                continue
            raise e
    raise ultimo_error


# --- FUNCIÓN PARA LIMPIAR TILDES Y EVITAR CUADROS ROTOS EN EL PDF ---
def limpiar_texto_pdf(texto):
    if not texto:
        return ""
    normalizado = unicodedata.normalize("NFD", str(texto))
    sin_tildes = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    return sin_tildes


# --- FUNCIÓN PARA DIVIDIR BLOQUES DE TEXTO EN LÍNEAS EXACTAS DEL PDF ---
def dividir_en_lineas(texto, ancho_max=112, num_lineas=12):
    texto_limpio = limpiar_texto_pdf(texto)
    lineas_resultado = []
    for parrafo in texto_limpio.split("\n"):
        if not parrafo.strip():
            lineas_resultado.append("")
        else:
            envueltas = textwrap.wrap(
                parrafo,
                width=ancho_max,
                break_long_words=False,
                replace_whitespace=False
            )
            lineas_resultado.extend(envueltas)
    lineas_resultado = lineas_resultado[:num_lineas]
    while len(lineas_resultado) < num_lineas:
        lineas_resultado.append("")
    return lineas_resultado


# --- FUNCIÓN ROBUSTA PARA MARCAR MODALIDAD (PRESENCIAL / TELEFÓNICA / VIRTUAL) ---
def aplicar_modalidad_pdf(page, modalidad_elegida):
    """
    Detecta dinámicamente los widgets de 'Botón de opción 2' (o cualquier botón/checkbox
    asociado a Presencial / Telefónica / Virtual) ordenándolos por posición horizontal (x0)
    y aplicando el estado 'On' exacto definido en el diccionario /AP -> /N de cada widget.
    """
    if "/Annots" not in page:
        return "/2"

    widgets_opcion2 = []
    for annot in page["/Annots"]:
        obj = annot.get_object()
        nombre = str(obj.get("/T", ""))
        parent = obj.get("/Parent")
        nombre_parent = str(parent.get_object().get("/T", "")) if parent else ""

        if nombre == "Botón de opción 2" or nombre_parent == "Botón de opción 2":
            rect = obj.get("/Rect", [0, 0, 0, 0])
            x0 = float(rect[0])
            estado_on = "/Yes"
            if "/AP" in obj and "/N" in obj["/AP"]:
                estados_n = list(obj["/AP"]["/N"].get_object().keys())
                for est in estados_n:
                    if str(est) != "/Off":
                        estado_on = str(est)
                        break
            widgets_opcion2.append((x0, obj, estado_on))

    # Ordenar de izquierda a derecha según el diseño visual del PS-F 019:
    # Posición 0 (izquierda): Presencial | Posición 1 (centro): Telefónica | Posición 2 (derecha): Virtual
    widgets_opcion2.sort(key=lambda item: item[0])

    indice_objetivo = {"Presencial": 0, "Telefónica": 1, "Virtual": 2}.get(modalidad_elegida, 0)
    valor_grupo = "/Off"

    for idx, (_, obj_widget, estado_on) in enumerate(widgets_opcion2):
        if idx == indice_objetivo:
            obj_widget[NameObject("/AS")] = NameObject(estado_on)
            obj_widget[NameObject("/V")] = NameObject(estado_on)
            valor_grupo = estado_on
            if "/Parent" in obj_widget:
                obj_widget["/Parent"].get_object()[NameObject("/V")] = NameObject(estado_on)
        else:
            obj_widget[NameObject("/AS")] = NameObject("/Off")

    return valor_grupo


# --- OBTENER API KEY SEGURA (SIN ERROR SI NO EXISTE secrets.toml LOCAL) ---
def obtener_api_key_secreta():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""


# --- BARRA LATERAL: CONFIGURACIÓN, GESTOR DE EQUIPOS Y CHECKLIST INTERACTIVO ---
with st.sidebar:
    st.header("⚙️ Configuración IA")
    api_key_secreta = obtener_api_key_secreta()
    api_key = st.text_input(
        "API Key de Gemini",
        value=api_key_secreta,
        type="password",
        placeholder="Pega tu llave aquí..."
    )

    st.divider()
    st.header("🏥 Gestión y Selección de Equipos")

    with st.expander("➕ Registrar nuevo equipo y protocolos",
                     expanded=(len(st.session_state["catalogo_equipos"]) == 0)):
        nuevo_tipo_eq = st.text_input(
            "Tipo de equipo (va al reporte):",
            placeholder="Ej: Analizador de Hematologia"
        )
        nueva_marca_eq = st.text_input("Marca:", placeholder="Ej: DIRUI")
        nuevo_modelo_eq = st.text_input("Modelo:", placeholder="Ej: BF-6800")
        proto_prev_txt = st.text_area(
            "Protocolo Mantenimiento Preventivo (una actividad por línea):",
            placeholder="Limpieza de camaras de conteo\nLavado de valvula rotativa\nConteo de fondo (Background)",
            height=95
        )
        proto_corr_txt = st.text_area(
            "Protocolo Mantenimiento Correctivo (una actividad por línea):",
            placeholder="Revision de alarmas hidraulicas\nPurga de lineas y sensores\nPrueba de control de calidad",
            height=95
        )

        if st.button("💾 Guardar equipo en catálogo", use_container_width=True):
            if nuevo_tipo_eq.strip() and (nueva_marca_eq.strip() or nuevo_modelo_eq.strip()):
                clave_eq = f"{nueva_marca_eq.strip()} {nuevo_modelo_eq.strip()} ({nuevo_tipo_eq.strip()})".strip()
                lista_prev = [l.strip() for l in proto_prev_txt.split("\n") if l.strip()]
                lista_corr = [l.strip() for l in proto_corr_txt.split("\n") if l.strip()]

                existente = st.session_state["catalogo_equipos"].get(clave_eq, {})
                st.session_state["catalogo_equipos"][clave_eq] = {
                    "tipo_equipo": nuevo_tipo_eq.strip(),
                    "marca": nueva_marca_eq.strip(),
                    "modelo": nuevo_modelo_eq.strip(),
                    "preventivo": lista_prev,
                    "correctivo": lista_corr,
                    "repuestos": existente.get("repuestos", {}),
                    "manuales": existente.get("manuales", [])
                }
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.success(f"Equipo '{clave_eq}' guardado.")
                st.rerun()
            else:
                st.warning("Ingresa al menos el Tipo de equipo y la Marca o Modelo.")

    lista_equipos = list(st.session_state["catalogo_equipos"].keys())
    actividades_seleccionadas = []

    if lista_equipos:
        equipo_actual_key = st.selectbox("Selecciona equipo para el reporte:", lista_equipos)
        info_equipo = st.session_state["catalogo_equipos"][equipo_actual_key]

        with st.expander(f"🔩 Agregar repuestos a {info_equipo['modelo'] or info_equipo['tipo_equipo']}"):
            r_ref = st.text_input("Referencia de parte:", placeholder="Ej: DR 2019960", key="side_rep_ref")
            r_desc = st.text_input("Descripción del repuesto:", placeholder="Ej: Lampara Halogena 12V",
                                   key="side_rep_desc")
            if st.button("➕ Añadir repuesto al equipo", use_container_width=True):
                if r_ref.strip() and r_desc.strip():
                    etiqueta_rep = f"{r_ref.strip()} - {r_desc.strip()}"
                    st.session_state["catalogo_equipos"][equipo_actual_key]["repuestos"][etiqueta_rep] = [
                        r_ref.strip(),
                        r_desc.strip()
                    ]
                    guardar_catalogo(st.session_state["catalogo_equipos"])
                    st.success("Repuesto vinculado al equipo.")
                    st.rerun()
                else:
                    st.warning("Escribe referencia y descripción.")

        st.divider()
        st.header(f"📋 Protocolo: {info_equipo['marca']} {info_equipo['modelo']}")
        tipo_servicio = st.selectbox(
            "Tipo de servicio",
            [
                "Mantenimiento Preventivo",
                "Mantenimiento Correctivo",
                "Mantenimiento Predictivo",
                "Instalación",
                "Acondicionamiento",
                "Aplicaciones",
                "Visita de seguimiento",
                "Otro"
            ]
        )
        cual_otro = ""
        if tipo_servicio == "Otro":
            cual_otro = st.text_input("Especifique cuál servicio:")

        if tipo_servicio == "Mantenimiento Correctivo":
            protocolo_activo = info_equipo.get("correctivo", [])
        else:
            protocolo_activo = info_equipo.get("preventivo", [])

        # --- CHECKLIST INTERACTIVO POR ACTIVIDAD (EXPORTA SOLO LAS MARCADAS) ---
        titulo_banner = info_equipo["modelo"] if info_equipo["modelo"] else info_equipo["tipo_equipo"]
        if protocolo_activo:
            st.markdown(f"**Selecciona las actividades ejecutadas ({titulo_banner}):**")
            for idx_act, paso in enumerate(protocolo_activo):
                marcado = st.checkbox(
                    paso,
                    value=True,
                    key=f"chk_proto_{equipo_actual_key}_{tipo_servicio}_{idx_act}"
                )
                if marcado:
                    actividades_seleccionadas.append(paso)
        else:
            st.caption("Este equipo aún no tiene actividades registradas para este tipo de servicio.")

        with st.expander("✏️ Editar protocolos de este equipo"):
            edit_prev = st.text_area(
                "Preventivo (una por línea):",
                value="\n".join(info_equipo.get("preventivo", [])),
                height=85,
                key=f"edit_prev_{equipo_actual_key}"
            )
            edit_corr = st.text_area(
                "Correctivo (una por línea):",
                value="\n".join(info_equipo.get("correctivo", [])),
                height=85,
                key=f"edit_corr_{equipo_actual_key}"
            )
            col_upd, col_del = st.columns(2)
            if col_upd.button("Actualizar", use_container_width=True):
                st.session_state["catalogo_equipos"][equipo_actual_key]["preventivo"] = [
                    l.strip() for l in edit_prev.split("\n") if l.strip()
                ]
                st.session_state["catalogo_equipos"][equipo_actual_key]["correctivo"] = [
                    l.strip() for l in edit_corr.split("\n") if l.strip()
                ]
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.rerun()
            if col_del.button("Eliminar equipo", use_container_width=True):
                del st.session_state["catalogo_equipos"][equipo_actual_key]
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.rerun()
    else:
        equipo_actual_key = None
        info_equipo = {
            "tipo_equipo": "",
            "marca": "",
            "modelo": "",
            "preventivo": [],
            "correctivo": [],
            "repuestos": {},
            "manuales": []
        }
        protocolo_activo = []
        st.info("👈 Crea tu primer equipo arriba para cargar su tipo, protocolos, manuales y repuestos.")
        tipo_servicio = st.selectbox(
            "Tipo de servicio",
            [
                "Mantenimiento Preventivo",
                "Mantenimiento Correctivo",
                "Mantenimiento Predictivo",
                "Instalación",
                "Acondicionamiento",
                "Aplicaciones",
                "Visita de seguimiento",
                "Otro"
            ]
        )
        cual_otro = st.text_input("Especifique cuál servicio:") if tipo_servicio == "Otro" else ""

# --- FORMULARIO PRINCIPAL EN PESTAÑAS ---
tab1, tab2, tab3, tab4 = st.tabs([
    "1️⃣ Cliente y Equipo",
    "2️⃣ Diagnóstico e IA",
    "3️⃣ Repuestos y Cierre",
    "4️⃣ Troubleshooting y Manuales IA"
])

with tab1:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Encabezado y Cliente")
        num_reporte = st.text_input("Reporte N° (máx 7 caracteres)", value="26-001")
        orden_servicio = st.text_input("Orden de servicio N°", value="OS-1045")
        cliente_nombre = st.text_input("Nombre del cliente / Institución", value="")
        cliente_contacto = st.text_input("Contacto (Bacteriólogo/Coordinador)", value="")
        cliente_direccion = st.text_input("Dirección", value="")
        c_tel, c_ciu = st.columns(2)
        cliente_tel = c_tel.text_input("Teléfono", value="")
        cliente_ciudad = c_ciu.text_input("Ciudad", value="")
        cliente_email = st.text_input("E-mail", value="")

    with col2:
        st.subheader("Información del Equipo y Tiempos")
        key_suffix = equipo_actual_key if equipo_actual_key else "sin_equipo"
        eq_desc = st.text_input(
            "Descripción / Tipo de equipo (importado al reporte)",
            value=info_equipo["tipo_equipo"],
            key=f"desc_{key_suffix}"
        )
        eq_marca = st.text_input(
            "Marca",
            value=info_equipo["marca"],
            key=f"marca_{key_suffix}"
        )
        eq_modelo = st.text_input(
            "Modelo",
            value=info_equipo["modelo"],
            key=f"modelo_{key_suffix}"
        )
        eq_sn = st.text_input("S/N (Serie)", value="")
        c_sw, c_fw = st.columns(2)
        eq_sw = c_sw.text_input("Versión SW", value="")
        eq_fw = c_fw.text_input("Versión FW", value="")

        modalidad = st.radio("Modalidad de atención", ["Presencial", "Telefónica", "Virtual"], horizontal=True)

        f1, f2, f3 = st.columns(3)
        fecha_sol = f1.text_input("Fecha solicitud", value=datetime.now().strftime("%d/%m/%y"))
        hora_sol = f1.text_input("Hora solicitud", value="08:00")
        fecha_ini = f2.text_input("Fecha inicio", value=datetime.now().strftime("%d/%m/%y"))
        hora_ini = f2.text_input("Hora inicio", value="09:00")
        fecha_fin = f3.text_input("Fecha finalización", value=datetime.now().strftime("%d/%m/%y"))
        hora_fin = f3.text_input("Hora finalización", value="11:30")

with tab2:
    st.subheader("Asistente de Redacción Técnica (NLP)")
    motivo_raw = st.text_area(
        "Motivo del servicio o falla reportada por el laboratorio:",
        value=st.session_state.get("motivo_desde_trouble", ""),
        placeholder="Describe el motivo de la visita o falla reportada...",
        height=70
    )
    notas_ingeniero = st.text_area(
        "Notas adicionales del ingeniero en campo:",
        value=st.session_state.get("notas_desde_trouble", ""),
        placeholder="Escribe hallazgos adicionales o mediciones realizadas...",
        height=100
    )

    if actividades_seleccionadas:
        actividades_formateadas = "; ".join(actividades_seleccionadas)
        texto_protocolo_importado = f"Ejecucion de protocolo de {tipo_servicio.lower()}: {actividades_formateadas}."
        if notas_ingeniero.strip():
            texto_protocolo_importado += f" Observaciones adicionales: {notas_ingeniero.strip()}"
    else:
        texto_protocolo_importado = notas_ingeniero

    if st.button("✨ Estandarizar Reporte con Inteligencia Artificial", type="primary"):
        resumen_protocolo = (
            "; ".join(actividades_seleccionadas)
            if actividades_seleccionadas
            else "Inspeccion y verificacion tecnica general"
        )

        def aplicar_respaldo_local():
            st.session_state["motivo_std"] = (
                f"Solicitud de {tipo_servicio.lower()} para {eq_desc} {eq_marca} {eq_modelo}: {motivo_raw[:120]}".strip()
            )
            hallazgo_txt = (
                motivo_raw.strip()
                if motivo_raw.strip()
                else f"Inspeccion tecnica programada de {eq_desc} {eq_marca} {eq_modelo}."
            )
            accion_txt = resumen_protocolo
            if notas_ingeniero.strip():
                accion_txt += f". {notas_ingeniero.strip()}"
            st.session_state["trabajo_std"] = (
                f"1. HALLAZGO: {hallazgo_txt}\n"
                f"2. ACCION TOMADA: {accion_txt}\n"
                "3. VERIFICACION: Se completan pruebas funcionales y de control de calidad con resultados conformes."
            )
            st.session_state["pendientes_std"] = (
                "Continuar monitoreo de control de calidad interno diario. Equipo operativo."
            )

        if not api_key:
            st.info("Modo local activado. Se exportaron las actividades marcadas directamente a Trabajo Realizado.")
            aplicar_respaldo_local()
        else:
            try:
                prompt = f"""
                Eres un Ingeniero Biomedico Senior especialista en laboratorio clinico (Labcare de Colombia).
                Redacta un reporte tecnico formal para el formato PS-F 019 del equipo:
- Tipo de equipo: {eq_desc}
- Marca: {eq_marca}
- Modelo: {eq_modelo}
- Tipo de servicio: {tipo_servicio}

                IMPORTANTE: Debes incorporar obligatoriamente en la seccion de TRABAJO_REALIZADO unicamente estas actividades seleccionadas del protocolo:
                {resumen_protocolo}

                Motivo reportado: {motivo_raw}
                Notas adicionales del ingeniero: {notas_ingeniero}

                NO uses tildes ni caracteres especiales, escribe en espanol claro y tecnico.
                Responde ESTRICTAMENTE con este formato separado por '|||':
                MOTIVO_ESTANDARIZADO (maximo 190 caracteres)
                |||
                TRABAJO_REALIZADO (redactado en tercera persona tecnica, estructurado en 1. HALLAZGO, 2. ACCION TOMADA incluyendo las actividades marcadas y 3. VERIFICACION, maximo 1150 caracteres, sin asteriscos ni markdown)
                |||
                PENDIENTES_RECOMENDACIONES (maximo 260 caracteres, sin asteriscos ni markdown)
                """
                texto_resp, modelo_usado = consultar_gemini_con_respaldo(api_key, [prompt])
                partes = texto_resp.split("|||")
                if len(partes) == 3:
                    st.session_state["motivo_std"] = partes[0].strip()
                    st.session_state["trabajo_std"] = partes[1].strip()
                    st.session_state["pendientes_std"] = partes[2].strip()
                    st.success(f"✅ Reporte generado por IA ({modelo_usado}) con las actividades seleccionadas.")
                else:
                    st.session_state["trabajo_std"] = texto_resp.strip()
            except Exception:
                st.warning("Cuota diaria de Gemini alcanzada o error de red. Se aplicó el motor técnico local.")
                aplicar_respaldo_local()

    firma_seleccion = "|".join(actividades_seleccionadas) + f"||{tipo_servicio}||{notas_ingeniero}"
    if st.session_state.get("ultima_firma_seleccion") != firma_seleccion:
        st.session_state["ultima_firma_seleccion"] = firma_seleccion
        if "trabajo_std" in st.session_state:
            del st.session_state["trabajo_std"]

    motivo_final = st.text_area(
        "Motivo del servicio (va al PDF):",
        value=st.session_state.get("motivo_std", motivo_raw),
        height=68
    )
    trabajo_final = st.text_area(
        "Trabajo realizado / Acción tomada (exporta las actividades marcadas, editable):",
        value=st.session_state.get("trabajo_std", texto_protocolo_importado),
        height=180
    )
    pendientes_final = st.text_area(
        "Actividades pendientes y/o recomendaciones (va al PDF):",
        value=st.session_state.get("pendientes_std", "Equipo operativo. Realizar control de calidad previo a rutina."),
        height=80
    )

with tab3:
    st.subheader(f"Partes Reemplazadas ({eq_marca} {eq_modelo} - 6 filas)")

    catalogo_repuestos_equipo = {"Ninguno": ("", "")}
    for etiq, par in info_equipo.get("repuestos", {}).items():
        catalogo_repuestos_equipo[etiq] = (par[0], par[1])

    if len(catalogo_repuestos_equipo) == 1:
        st.info(
            "Este equipo aún no tiene repuestos registrados. Puedes agregarlos en el panel izquierdo (`🔩 Agregar repuestos`) o ingresar uno rápido aquí abajo."
        )

    if equipo_actual_key:
        with st.expander("➕ Ingresar nuevo repuesto al listado de este equipo"):
            c_r1, c_r2, c_r3 = st.columns([1.2, 2.5, 1])
            ref_rapida = c_r1.text_input("Ref. de parte", key="tab3_ref")
            desc_rapida = c_r2.text_input("Descripción", key="tab3_desc")
            if c_r3.button("Guardar en equipo", use_container_width=True):
                if ref_rapida.strip() and desc_rapida.strip():
                    etiq_nueva = f"{ref_rapida.strip()} - {desc_rapida.strip()}"
                    st.session_state["catalogo_equipos"][equipo_actual_key]["repuestos"][etiq_nueva] = [
                        ref_rapida.strip(),
                        desc_rapida.strip()
                    ]
                    guardar_catalogo(st.session_state["catalogo_equipos"])
                    st.rerun()

    opciones_rep = list(catalogo_repuestos_equipo.keys())
    repuestos_elegidos = []

    for i in range(6):
        c_rep, c_cant = st.columns([3, 1])
        sel = c_rep.selectbox(
            f"Repuesto instalado {i + 1}",
            opciones_rep,
            index=0,
            key=f"rep_sel_{key_suffix}_{i}"
        )
        cant = c_cant.number_input(
            f"Cantidad {i + 1}",
            min_value=0,
            max_value=50,
            value=0,
            key=f"rep_cant_{key_suffix}_{i}"
        )
        repuestos_elegidos.append((sel, cant))

    st.divider()
    st.subheader("Verificación Obligatoria de Cierre")
    c_izq, c_der = st.columns(2)
    with c_izq:
        chk_limpio = st.checkbox("¿El equipo queda limpio?", value=True)
        chk_satisfaccion = st.checkbox("¿Se recibe a satisfacción el trabajo?", value=True)
        resp_usuario = st.text_input("Nombre responsable (Laboratorio)", value=cliente_contacto)
    with c_der:
        chk_aplicaciones = st.checkbox("¿Se solicita soporte técnico de aplicaciones?", value=False)
        chk_calidad = st.checkbox("¿Se solicita soporte técnico de control de calidad?", value=False)
        chk_funcionando = st.checkbox("¿El equipo queda funcionando correctamente?", value=True)
        resp_ingeniero = st.text_input("Nombre ingeniero(a) Labcare", value="Leonardo Leal")

    if st.button("📄 Generar Reporte Oficial PS-F 019 (PDF)", type="primary"):
        if not chk_funcionando or not chk_limpio:
            st.error(
                "⚠️ Bloqueo de calidad: Debes confirmar que el equipo queda limpio y funcionando correctamente antes de cerrar el reporte."
            )
        else:
            try:
                reader = PdfReader("PS- F 019-Reporte Soporte Técnico de Ingeniería V8.pdf")
                writer = PdfWriter()
                writer.append(reader)

                cuadros_inferiores = []
                annots_pagina = writer.pages[0].get("/Annots", [])
                for annot in annots_pagina:
                    obj = annot.get_object()
                    nombre_campo = str(obj.get("/T", ""))
                    rect = obj.get("/Rect", [0, 0, 0, 0])
                    x0, y0, x1, y1 = [float(v) for v in rect]
                    if y0 < 180 and (x1 - x0) < 25 and nombre_campo.startswith("Campo de texto"):
                        cuadros_inferiores.append((x0, y0, nombre_campo))

                nombres_casillas_sino = {c[2] for c in cuadros_inferiores}

                for page in writer.pages:
                    if "/Annots" in page:
                        for annot in page["/Annots"]:
                            obj = annot.get_object()
                            nombre_campo = str(obj.get("/T", ""))
                            if "/Ff" in obj:
                                flags = int(obj["/Ff"])
                                if flags & 8192:
                                    obj[NameObject("/Ff")] = NumberObject(flags & ~8192)
                            if "/DA" in obj:
                                if nombre_campo in nombres_casillas_sino:
                                    obj[NameObject("/DA")] = TextStringObject("/Helv 6.5 Tf 0 g")
                                else:
                                    obj[NameObject("/DA")] = TextStringObject("/Helv 8.5 Tf 0 g")

                # Ancho ajustado al tamaño real de los renglones del formato PS-F 019
                lineas_motivo = dividir_en_lineas(motivo_final, ancho_max=112, num_lineas=2)
                lineas_trabajo = dividir_en_lineas(trabajo_final, ancho_max=112, num_lineas=12)
                lineas_pendientes = dividir_en_lineas(pendientes_final, ancho_max=112, num_lineas=3)

                # Marcar dinámicamente la modalidad (Presencial / Telefónica / Virtual) en el PDF
                valor_modalidad_pdf = aplicar_modalidad_pdf(writer.pages[0], modalidad)

                campos_repuestos_pdf = [
                    ("Campo de texto 25", "Campo de texto 31", "Campo de texto 37"),
                    ("Campo de texto 26", "Campo de texto 34", "Campo de texto 40"),
                    ("Campo de texto 27", "Campo de texto 32", "Campo de texto 38"),
                    ("Campo de texto 28", "Campo de texto 35", "Campo de texto 41"),
                    ("Campo de texto 29", "Campo de texto 33", "Campo de texto 39"),
                    ("Campo de texto 30", "Campo de texto 36", "Campo de texto 42"),
                ]

                datos_pdf = {
                    "Campo de texto 1": limpiar_texto_pdf(num_reporte),
                    "Campo de texto 2": limpiar_texto_pdf(orden_servicio),
                    "Campo de texto 3": limpiar_texto_pdf(cliente_nombre),
                    "Campo de texto 4": limpiar_texto_pdf(cliente_contacto),
                    "Campo de texto 5": limpiar_texto_pdf(cliente_direccion),
                    "Campo de texto 12": limpiar_texto_pdf(cliente_tel),
                    "Campo de texto 13": limpiar_texto_pdf(cliente_ciudad),
                    "Campo de texto 14": limpiar_texto_pdf(cliente_email),
                    "Campo de texto 6": limpiar_texto_pdf(eq_desc),
                    "Campo de texto 7": limpiar_texto_pdf(eq_marca),
                    "Campo de texto 8": limpiar_texto_pdf(eq_modelo),
                    "Campo de texto 9": limpiar_texto_pdf(eq_sn),
                    "Campo de texto 10": limpiar_texto_pdf(eq_sw),
                    "Campo de texto 11": limpiar_texto_pdf(eq_fw),
                    "Cuadro combinado 1": limpiar_texto_pdf(tipo_servicio),
                    "Campo de texto 59": limpiar_texto_pdf(cual_otro),
                    "Botón de opción 2": valor_modalidad_pdf,
                    "Campo de texto 18": limpiar_texto_pdf(fecha_sol),
                    "Campo de texto 19": limpiar_texto_pdf(hora_sol),
                    "Campo de texto 58": limpiar_texto_pdf(fecha_ini),
                    "Campo de texto 57": limpiar_texto_pdf(hora_ini),
                    "Campo de texto 20": limpiar_texto_pdf(fecha_fin),
                    "Campo de texto 21": limpiar_texto_pdf(hora_fin),
                    "Campo de texto 75": lineas_motivo[0],
                    "Campo de texto 76": lineas_motivo[1],
                    "Campo de texto 63": lineas_trabajo[0],
                    "Campo de texto 64": lineas_trabajo[1],
                    "Campo de texto 65": lineas_trabajo[2],
                    "Campo de texto 66": lineas_trabajo[3],
                    "Campo de texto 67": lineas_trabajo[4],
                    "Campo de texto 68": lineas_trabajo[5],
                    "Campo de texto 69": lineas_trabajo[6],
                    "Campo de texto 70": lineas_trabajo[7],
                    "Campo de texto 71": lineas_trabajo[8],
                    "Campo de texto 72": lineas_trabajo[9],
                    "Campo de texto 73": lineas_trabajo[10],
                    "Campo de texto 74": lineas_trabajo[11],
                    "Campo de texto 60": lineas_pendientes[0],
                    "Campo de texto 61": lineas_pendientes[1],
                    "Campo de texto 62": lineas_pendientes[2],
                    "Campo de texto 43": limpiar_texto_pdf(resp_usuario),
                    "Campo de texto 44": limpiar_texto_pdf(resp_ingeniero),
                }

                for idx, (sel, cant) in enumerate(repuestos_elegidos):
                    ref, desc = catalogo_repuestos_equipo[sel]
                    c_ref, c_desc, c_cant = campos_repuestos_pdf[idx]
                    datos_pdf[c_ref] = limpiar_texto_pdf(ref)
                    datos_pdf[c_desc] = limpiar_texto_pdf(desc)
                    datos_pdf[c_cant] = str(cant) if (cant > 0 and ref) else ""

                izq = sorted([c for c in cuadros_inferiores if c[0] < 300], key=lambda c: (-round(c[1] / 5), c[0]))
                der = sorted([c for c in cuadros_inferiores if c[0] >= 300], key=lambda c: (-round(c[1] / 5), c[0]))

                if len(izq) == 4:
                    datos_pdf[izq[0][2]] = "X" if chk_limpio else ""
                    datos_pdf[izq[1][2]] = "" if chk_limpio else "X"
                    datos_pdf[izq[3][2]] = "X" if chk_satisfaccion else ""
                    datos_pdf[izq[2][2]] = "" if chk_satisfaccion else "X"

                if len(der) == 6:
                    datos_pdf[der[0][2]] = "X" if chk_aplicaciones else ""
                    datos_pdf[der[1][2]] = "" if chk_aplicaciones else "X"
                    datos_pdf[der[2][2]] = "X" if chk_calidad else ""
                    datos_pdf[der[3][2]] = "" if chk_calidad else "X"
                    datos_pdf[der[4][2]] = "X" if chk_funcionando else ""
                    datos_pdf[der[5][2]] = "" if chk_funcionando else "X"

                writer.update_page_form_field_values(writer.pages[0], datos_pdf, auto_regenerate=False)
                # Reaplicar los estados visuales /AS de los botones de opción tras actualizar campos
                aplicar_modalidad_pdf(writer.pages[0], modalidad)

                buffer_pdf = io.BytesIO()
                writer.write(buffer_pdf)
                buffer_pdf.seek(0)

                st.success(f"🎉 ¡Reporte PS-F 019 generado exitosamente para {eq_desc} {eq_marca} {eq_modelo}!")
                st.download_button(
                    label="⬇️ Descargar Reporte PS-F 019 Diligenciado",
                    data=buffer_pdf,
                    file_name=f"PS-F019_{eq_modelo or 'Equipo'}_{num_reporte}.pdf",
                    mime="application/pdf"
                )
            except Exception as e:
                st.error(f"Error al generar el PDF: {e}")

# --- PESTAÑA 4: TROUBLESHOOTING MULTIMODAL Y GESTIÓN DE MANUALES ---
with tab4:
    st.subheader(f"🛠️ Troubleshooting Asistido por IA — {eq_marca} {eq_modelo}")
    st.caption(
        "Carga los manuales de servicio o usuario del equipo y consulta códigos de error, síntomas o capturas de pantalla."
    )

    col_man, col_diag = st.columns([1.1, 1.9])

    with col_man:
        st.markdown("#### 📚 Base Documental del Equipo")
        manuales_guardados = info_equipo.get("manuales", [])

        if manuales_guardados:
            st.success(f"Manuales vinculados ({len(manuales_guardados)}):")
            for m_ruta in manuales_guardados:
                st.markdown(f"- 📄 `{os.path.basename(m_ruta)}`")
        else:
            st.info("Aún no hay manuales cargados para este equipo.")

        archivos_subidos = st.file_uploader(
            "Subir Manual de Servicio o Usuario (PDF / TXT)",
            type=["pdf", "txt"],
            accept_multiple_files=True,
            key=f"uploader_manual_{key_suffix}"
        )

        if st.button("📥 Guardar manuales en el equipo", use_container_width=True):
            if not equipo_actual_key:
                st.warning("Primero registra o selecciona un equipo en el panel izquierdo.")
            elif archivos_subidos:
                lista_rutas = st.session_state["catalogo_equipos"][equipo_actual_key].setdefault("manuales", [])
                for arch in archivos_subidos:
                    ruta_destino = os.path.join(CARPETA_MANUALES, arch.name)
                    with open(ruta_destino, "wb") as f_out:
                        f_out.write(arch.getbuffer())
                    if ruta_destino not in lista_rutas:
                        lista_rutas.append(ruta_destino)
                guardar_catalogo(st.session_state["catalogo_equipos"])
                st.success("✅ Manuales guardados y vinculados al equipo.")
                st.rerun()
            else:
                st.warning("Selecciona al menos un archivo PDF o TXT.")

    with col_diag:
        st.markdown("#### 🔍 Consulta de Falla, Código o Captura de Pantalla")
        codigo_error_input = st.text_input(
            "Código de error / Alarma (opcional):",
            placeholder="Ej: E-042, Absorbance Low, Sample Probe Clog..."
        )
        descripcion_falla_input = st.text_area(
            "Describe el síntoma observado en el analizador:",
            placeholder="Ej: El equipo detiene la corrida al aspirar reactivo R2 y muestra alerta de burbujas en pantalla...",
            height=90
        )
        captura_error = st.file_uploader(
            "Subir captura de pantalla o foto de la alarma (PNG / JPG):",
            type=["png", "jpg", "jpeg"],
            key=f"captura_error_{key_suffix}"
        )

        if captura_error is not None:
            st.image(captura_error, caption="Captura adjunta para análisis", width=320)

        if st.button("🧠 Analizar Falla y Buscar Solución (Troubleshooting)", type="primary"):
            if not codigo_error_input.strip() and not descripcion_falla_input.strip() and captura_error is None:
                st.warning("Ingresa un código de error, una descripción del síntoma o sube una captura de pantalla.")
            else:
                consulta_total = f"{codigo_error_input} {descripcion_falla_input}".strip()
                contexto_manual = buscar_en_manuales(manuales_guardados, consulta_total)

                if not api_key:
                    st.warning(
                        "Ingresa tu API Key de Gemini en el panel izquierdo para analizar imágenes y manuales con IA.")
                    if contexto_manual:
                        st.session_state["resultado_troubleshooting"] = (
                            f"### Coincidencias encontradas en tus manuales locales:\n\n{contexto_manual[:3500]}"
                        )
                else:
                    try:
                        prompt_trouble = f"""
                        Eres un Especialista Senior de Soporte Tecnico Biomedico de Labcare de Colombia.
                        Analiza la siguiente falla reportada para el equipo:
- Tipo: {eq_desc}
- Marca: {eq_marca}
- Modelo: {eq_modelo}
- Codigo de error ingresado: {codigo_error_input or 'No especificado'}
- Sintoma descrito: {descripcion_falla_input or 'Ver captura adjunta'}

                        Extractos relevantes de los manuales de servicio/usuario cargados:
                        {contexto_manual if contexto_manual else 'No se encontraron fragmentos textuales; usa tu conocimiento tecnico oficial del fabricante.'}

                        Entrega una guia practica de Troubleshooting estructurada en español claro:
1. **Interpretacion del Error / Alarma** (que significa y que subsistema involucra).
2. **Causas Raiz Mas Probables** (ordenadas de mayor a menor frecuencia).
3. **Pasos de Verificacion y Solucion en Campo** (lista numerada paso a paso para el ingeniero).
4. **Repuestos o Consumibles a Verificar**.
                        """
                        contenidos_ia = [prompt_trouble]
                        if captura_error is not None:
                            imagen_bytes = captura_error.getvalue()
                            mime_img = captura_error.type or "image/png"
                            contenidos_ia.append(
                                types.Part.from_bytes(data=imagen_bytes, mime_type=mime_img)
                            )

                        with st.spinner("Analizando manuales, códigos e imagen..."):
                            texto_ia, modelo_usado = consultar_gemini_con_respaldo(api_key, contenidos_ia)
                            st.session_state["resultado_troubleshooting"] = texto_ia
                            st.caption(f"Análisis generado con `{modelo_usado}`")
                    except Exception as err_ia:
                        if "429" in str(err_ia):
                            st.warning(
                                "Cuota diaria gratuita de Gemini alcanzada (20 req/día). Mostrando resultados directos de tus manuales locales:"
                            )
                        else:
                            st.warning(f"No se pudo conectar con Gemini ({err_ia}). Mostrando respaldo local:")

                        guia_local = (
                            f"### Diagnóstico Local Preliminar — {eq_marca} {eq_modelo}\n"
                            f"- **Consulta:** `{consulta_total or 'Captura adjunta'}`\n"
                            f"- **Verificación recomendada:** Revisar alimentación, sensores, líneas hidráulicas/neumáticas y ejecutar autodiagnóstico del subsistema afectado.\n\n"
                        )
                        if contexto_manual:
                            guia_local += f"#### Extractos encontrados en tus manuales:\n{contexto_manual[:3500]}"
                        else:
                            guia_local += "_No hay manuales vinculados o no hubo coincidencias exactas. Recuerda presionar **📥 Guardar manuales en el equipo** tras subir el PDF._"
                        st.session_state["resultado_troubleshooting"] = guia_local

        if "resultado_troubleshooting" in st.session_state:
            st.divider()
            st.markdown("### 📋 Guía de Solución Sugerida")
            st.markdown(st.session_state["resultado_troubleshooting"])

            if st.button("📥 Enviar diagnóstico a Pestaña 2 (Reporte PS-F 019)"):
                resumen_falla = f"Alarma/Error: {codigo_error_input}. {descripcion_falla_input}".strip()
                st.session_state["motivo_desde_trouble"] = resumen_falla
                st.session_state["notas_desde_trouble"] = (
                    f"Diagnostico y troubleshooting aplicado segun manual tecnico: {st.session_state['resultado_troubleshooting'][:450]}"
                )
                st.success("✅ Diagnóstico transferido a la Pestaña 2 (`2️⃣ Diagnóstico e IA`).")
