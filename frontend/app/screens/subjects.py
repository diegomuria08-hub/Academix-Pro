import flet as ft
from app.core.api_client import api
from app.core.state import state
from app.theme.colors import AcademixColors
from app.theme.copyright import build_copyright_footer

COLOR_PALETTE = [
    ("#00E5FF", "Cian Neón"),
    ("#7C4DFF", "Púrpura Neón"),
    ("#00E676", "Verde Esmeralda"),
    ("#FF9100", "Ámbar Neón"),
    ("#FF1744", "Rosa Neón"),
    ("#2979FF", "Azul Eléctrico"),
]

_current_subjects_cache = []
_is_subjects_fetching = False

def SubjectsScreen(page: ft.Page, view_mode: str = "notas"):
    """
    Pantalla interactiva con CRUD completo de Materias y Evaluaciones conectado a Supabase / PostgreSQL.
    Soporta modo Universidad (semestral) y modo Liceo (anual con 3 lapsos escolares independientes y definitiva final).
    """
    subjects_container = ft.Column(spacing=16)
    loading_ring = ft.ProgressBar(visible=False, color=AcademixColors.CYAN_NEON)
    
    current_subjects_cache = _current_subjects_cache
    subject_cards_map = {}

    def is_student_high_school():
        if not state.current_user:
            return False
        profile = state.current_user.get("profile", {})
        settings = state.current_user.get("settings", {})
        st = profile.get("student_type")
        em = settings.get("evaluation_mode")
        return st in ["high_school", "StudentType.high_school"] or em == "liceo"

    def get_total_lapsos():
        if state.current_user and state.current_user.get("settings"):
            return int(state.current_user["settings"].get("total_lapsos", 3) or 3)
        return 3

    def get_initial_lapso():
        if state.current_user and state.current_user.get("settings"):
            return int(state.current_user["settings"].get("current_lapso", 1) or 1)
        return 1

    def get_initial_corte():
        if state.current_user and state.current_user.get("settings"):
            val = int(state.current_user["settings"].get("current_corte", 1) or 1)
            return min(3, max(1, val))
        return 1

    UNIVERSITY_CORTE_WEIGHTS = {1: 30.0, 2: 30.0, 3: 40.0}
    selected_lapso = [get_initial_lapso()]
    selected_corte = [get_initial_corte()]

    def recalculate_subject_metrics_locally(sub):
        max_scale = float(sub.get("max_scale", 20.0))
        passing_grade = float(sub.get("passing_grade", 10.0))
        evals = sub.get("evaluations", [])
        is_liceo = is_student_high_school()
        tot_lapsos = get_total_lapsos()

        if is_liceo:
            lapsos_completed_grades = []
            lapsos_summary = []

            for l_num in range(1, tot_lapsos + 1):
                l_evals = [ev for ev in evals if (ev.get("lapso_number", 1) or 1) == l_num]
                l_pts = 0.0
                l_weight = 0.0
                graded_count = 0

                for ev in l_evals:
                    grade_obj = ev.get("grade")
                    score_val = grade_obj.get("score") if grade_obj else None
                    w = float(ev.get("weight_percent", 0.0))
                    if score_val is not None:
                        pts = round(float(score_val) * (w / 100.0), 2)
                        l_pts += pts
                        l_weight += w
                        graded_count += 1

                l_pts = round(l_pts, 2)
                l_weight = round(l_weight, 1)

                if graded_count > 0:
                    lapsos_completed_grades.append(l_pts)
                    g_val = l_pts
                else:
                    g_val = None

                lapsos_summary.append({
                    "lapso": l_num,
                    "grade": g_val,
                    "accumulated_points": l_pts,
                    "evaluated_percent": l_weight,
                    "is_completed": l_weight >= 100.0,
                    "eval_count": len(l_evals),
                })

            sub["lapsos_summary"] = lapsos_summary
            sub["annual_definitiva"] = round(sum(lapsos_completed_grades) / len(lapsos_completed_grades), 2) if lapsos_completed_grades else None

            # Métricas para el lapso activo actualmente seleccionado
            active_data = next((item for item in lapsos_summary if item["lapso"] == selected_lapso[0]), None)
            accum_pts = active_data["accumulated_points"] if active_data else 0.0
            accum_pct = active_data["evaluated_percent"] if active_data else 0.0

        else:
            cortes_summary = []
            has_any_graded = False
            total_weighted_pts = 0.0
            total_sem_eval_pct = 0.0

            for c_num in (1, 2, 3):
                c_w = UNIVERSITY_CORTE_WEIGHTS[c_num]
                c_max_pts = round(max_scale * (c_w / 100.0), 2)
                c_evals = [ev for ev in evals if min(3, max(1, int(ev.get("corte_number", 1) or 1))) == c_num]
                c_weighted_pts = 0.0
                c_weight = 0.0
                graded_count = 0

                for ev in c_evals:
                    grade_obj = ev.get("grade")
                    score_val = grade_obj.get("score") if grade_obj else None
                    w = float(ev.get("weight_percent", 0.0))
                    if score_val is not None:
                        pts = round(float(score_val) * (w / 100.0), 2)
                        c_weighted_pts += pts
                        c_weight += w
                        graded_count += 1

                c_weighted_pts = round(c_weighted_pts, 2)
                c_weight = round(c_weight, 1)

                if graded_count > 0 and c_weight > 0:
                    has_any_graded = True
                    c_grade = round((c_weighted_pts / c_weight) * 100.0, 2)
                else:
                    c_grade = None

                total_weighted_pts += c_weighted_pts
                total_sem_eval_pct += c_weight

                cortes_summary.append({
                    "corte": c_num,
                    "weight_percent": c_w,
                    "max_points": c_max_pts,
                    "grade": c_grade,
                    "accumulated_points": c_weighted_pts,
                    "weighted_points": c_weighted_pts,
                    "evaluated_percent": c_weight,
                    "is_completed": c_weight >= c_w,
                    "eval_count": len(c_evals),
                })

            sub["cortes_summary"] = cortes_summary
            sub["semester_definitiva"] = round(total_weighted_pts, 2) if has_any_graded else None
            sub["semester_evaluated_percent"] = round(total_sem_eval_pct, 1)

            accum_pts = sub["semester_definitiva"] if sub["semester_definitiva"] is not None else 0.0
            accum_pct = sub["semester_evaluated_percent"]

        is_passed = accum_pts >= passing_grade
        points_needed = round(max(0.0, passing_grade - accum_pts), 2) if not is_passed else 0.0
        remaining_weight = max(0.0, round(100.0 - accum_pct, 1))
        max_possible = min(max_scale, round(accum_pts + max_scale * (remaining_weight / 100.0), 2))

        required_avg = None
        if is_passed:
            required_avg = 0.0
        elif remaining_weight > 0:
            required_avg = round(points_needed / (remaining_weight / 100.0), 2)

        sub["accumulated_points"] = accum_pts
        sub["accumulated_percent"] = accum_pct
        sub["is_passed"] = is_passed
        sub["points_needed_to_pass"] = points_needed
        sub["max_possible_grade"] = max_possible
        sub["required_average_remaining"] = required_avg

    def show_snack(message: str, error: bool = False):
        snack = ft.SnackBar(
            content=ft.Text(message, color=ft.Colors.WHITE),
            bgcolor=ft.Colors.RED_900 if error else ft.Colors.BLUE_GREY_900,
        )
        page.show_dialog(snack)

    lapso_bar_container = ft.Container(visible=True)

    def render_lapso_bar():
        is_liceo = is_student_high_school()
        lapso_bar_container.visible = True

        if is_liceo:
            total_l = get_total_lapsos()
            current_cursando = get_initial_lapso()
            bar_buttons = []
            for l_idx in range(1, total_l + 1):
                is_active = (l_idx == selected_lapso[0])
                is_current = (l_idx == current_cursando)

                def make_change_lapso(idx):
                    def _change(e):
                        selected_lapso[0] = idx
                        for s_item in current_subjects_cache:
                            recalculate_subject_metrics_locally(s_item)
                        render_lapso_bar()
                        render_subjects(current_subjects_cache)
                        try:
                            page.update()
                        except Exception:
                            pass
                    return _change

                bar_buttons.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(
                                    ft.Icons.CHECK_CIRCLE if is_active else (ft.Icons.PLAY_ARROW_ROUNDED if is_current else ft.Icons.RADIO_BUTTON_UNCHECKED),
                                    size=13,
                                    color=AcademixColors.CYAN_NEON if is_active else (AcademixColors.YELLOW_NEON if is_current else ft.Colors.with_opacity(0.45, ft.Colors.WHITE)),
                                ),
                                ft.Column(
                                    [
                                        ft.Text(f"{l_idx}º Lapso", size=11.5, weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.NORMAL, color=ft.Colors.WHITE if is_active else ft.Colors.with_opacity(0.75, ft.Colors.WHITE)),
                                        *([ft.Text("Actual", size=9, weight=ft.FontWeight.BOLD, color=AcademixColors.YELLOW_NEON)] if is_current else []),
                                    ],
                                    spacing=0,
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                            ],
                            spacing=4,
                            alignment=ft.MainAxisAlignment.CENTER,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=ft.Colors.with_opacity(0.24 if is_active else 0.06, AcademixColors.CYAN_NEON if is_active else ft.Colors.WHITE),
                        border=ft.Border.all(1.5 if is_active else 1, AcademixColors.CYAN_NEON if is_active else (AcademixColors.YELLOW_NEON if is_current else ft.Colors.with_opacity(0.18, ft.Colors.WHITE))),
                        border_radius=10,
                        padding=ft.Padding(4, 7, 4, 7),
                        expand=1,
                        on_click=make_change_lapso(l_idx),
                    )
                )

            header_left_txt = f"Visualizando: {selected_lapso[0]}º Lapso"
            header_right_txt = f"Cursando: {current_cursando}º Lapso"
        else:
            current_cursando = get_initial_corte()
            bar_buttons = []
            for c_idx in (1, 2, 3):
                c_w = int(UNIVERSITY_CORTE_WEIGHTS[c_idx])
                c_pts_cap = 6 if c_idx in (1, 2) else 8
                is_active = (c_idx == selected_corte[0])
                is_current = (c_idx == current_cursando)

                def make_change_corte(idx):
                    def _change(e):
                        selected_corte[0] = idx
                        for s_item in current_subjects_cache:
                            recalculate_subject_metrics_locally(s_item)
                        render_lapso_bar()
                        render_subjects(current_subjects_cache)
                        try:
                            page.update()
                        except Exception:
                            pass
                    return _change

                bar_buttons.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Icon(
                                    ft.Icons.CHECK_CIRCLE if is_active else (ft.Icons.PLAY_ARROW_ROUNDED if is_current else ft.Icons.RADIO_BUTTON_UNCHECKED),
                                    size=13,
                                    color=AcademixColors.CYAN_NEON if is_active else (AcademixColors.YELLOW_NEON if is_current else ft.Colors.with_opacity(0.45, ft.Colors.WHITE)),
                                ),
                                ft.Column(
                                    [
                                        ft.Text(f"{c_idx}° Corte ({c_w}% · {c_pts_cap}pts)", size=10.5, weight=ft.FontWeight.BOLD if is_active else ft.FontWeight.NORMAL, color=ft.Colors.WHITE if is_active else ft.Colors.with_opacity(0.75, ft.Colors.WHITE)),
                                        *([ft.Text("Actual", size=9, weight=ft.FontWeight.BOLD, color=AcademixColors.YELLOW_NEON)] if is_current else []),
                                    ],
                                    spacing=0,
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                            ],
                            spacing=4,
                            alignment=ft.MainAxisAlignment.CENTER,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        bgcolor=ft.Colors.with_opacity(0.24 if is_active else 0.06, AcademixColors.CYAN_NEON if is_active else ft.Colors.WHITE),
                        border=ft.Border.all(1.5 if is_active else 1, AcademixColors.CYAN_NEON if is_active else (AcademixColors.YELLOW_NEON if is_current else ft.Colors.with_opacity(0.18, ft.Colors.WHITE))),
                        border_radius=10,
                        padding=ft.Padding(4, 7, 4, 7),
                        expand=1,
                        on_click=make_change_corte(c_idx),
                    )
                )

            sel_w = int(UNIVERSITY_CORTE_WEIGHTS[selected_corte[0]])
            sel_cap = 6 if selected_corte[0] in (1, 2) else 8
            header_left_txt = f"Visualizando: {selected_corte[0]}° Corte ({sel_w}% · {sel_cap} pts)"
            header_right_txt = f"Cursando: {current_cursando}° Corte"

        lapso_bar_container.content = ft.Column(
            [
                ft.Row(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.CALENDAR_MONTH, size=15, color=AcademixColors.CYAN_NEON),
                                ft.Text(header_left_txt, size=12, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                            ],
                            spacing=6,
                        ),
                        ft.Text(header_right_txt, size=11, weight=ft.FontWeight.BOLD, color=AcademixColors.YELLOW_NEON),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(bar_buttons, spacing=6),
            ],
            spacing=8,
        )
        lapso_bar_container.padding = 12
        lapso_bar_container.border_radius = 14
        lapso_bar_container.bgcolor = ft.Colors.with_opacity(0.18, "#0D1B2A")
        lapso_bar_container.border = ft.Border.all(1, ft.Colors.with_opacity(0.15, ft.Colors.WHITE))

    import threading

    def load_data(force: bool = False):
        global _is_subjects_fetching
        if _is_subjects_fetching and not force:
            return

        def _fetch():
            global _is_subjects_fetching
            _is_subjects_fetching = True
            if not current_subjects_cache:
                loading_ring.visible = True
                try:
                    page.update()
                except Exception:
                    pass
            try:
                resp = api.get_subjects()
                if resp.status_code == 200:
                    subjects = resp.json()
                    current_subjects_cache.clear()
                    current_subjects_cache.extend(subjects)
                    state.cached_subjects = current_subjects_cache
                    selected_lapso[0] = get_initial_lapso()
                    render_lapso_bar()
                    render_subjects(subjects)
                else:
                    show_snack("Error al cargar materias de la base de datos", error=True)
            except Exception as ex:
                show_snack(f"Error de conexión: {ex}", error=True)
            finally:
                _is_subjects_fetching = False
                loading_ring.visible = False
                try:
                    page.update()
                except Exception:
                    pass

        # Renderizar al instante con datos en memoria sincronizando con el lapso del usuario
        selected_lapso[0] = get_initial_lapso()
        render_lapso_bar()
        render_subjects(current_subjects_cache)
        threading.Thread(target=_fetch, daemon=True).start()

    # ─── Modal para Crear / Editar Materia ───────────────────────
    def open_subject_modal(subject_to_edit=None):
        is_edit = subject_to_edit is not None
        title_text = "Editar Materia" if is_edit else "Nueva Materia"

        modal_error = ft.Text("", color=AcademixColors.ERROR, size=12, visible=False)

        name_field = ft.TextField(
            label="Nombre de la Materia",
            value=subject_to_edit.get("name", "") if is_edit else "",
            hint_text="Ej: Cálculo I, Programación Web",
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=AcademixColors.CYAN_NEON, width=1.2)),
            color=ft.Colors.WHITE,
        )

        credits_field = ft.TextField(
            label="Unidades de Crédito / Horas",
            value=str(subject_to_edit.get("credits", 3)) if is_edit else "3",
            keyboard_type=ft.KeyboardType.NUMBER,
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=ft.Colors.with_opacity(0.3, ft.Colors.WHITE))),
            color=ft.Colors.WHITE,
        )

        selected_color = [subject_to_edit.get("color_hex", "#00E5FF") if is_edit else "#00E5FF"]
        color_swatches = []
        color_row = ft.Row(spacing=10)

        def make_select_color(col):
            def select_c(e):
                selected_color[0] = col
                for swatch, c in color_swatches:
                    swatch.border = ft.Border.all(2.5, ft.Colors.WHITE if c == col else ft.Colors.TRANSPARENT)
                page.update()
            return select_c

        for hex_code, color_label in COLOR_PALETTE:
            swatch = ft.Container(
                width=32,
                height=32,
                border_radius=16,
                bgcolor=hex_code,
                border=ft.Border.all(2.5, ft.Colors.WHITE if hex_code == selected_color[0] else ft.Colors.TRANSPARENT),
                tooltip=color_label,
                on_click=make_select_color(hex_code),
            )
            color_swatches.append((swatch, hex_code))
            color_row.controls.append(swatch)

        def save_subject(e):
            modal_error.visible = False
            name = name_field.value.strip() if name_field.value else ""
            if not name:
                modal_error.value = "El nombre de la materia es obligatorio"
                modal_error.visible = True
                page.update()
                return

            try:
                credits_val = int(credits_field.value or 0)
                if credits_val < 0:
                    modal_error.value = "Los créditos no pueden ser negativos"
                    modal_error.visible = True
                    page.update()
                    return
            except ValueError:
                modal_error.value = "Los créditos deben ser un número entero"
                modal_error.visible = True
                page.update()
                return

            payload = {
                "name": name,
                "credits": credits_val,
                "color_hex": selected_color[0],
            }

            try:
                if is_edit:
                    resp = api.update_subject(subject_to_edit["id"], payload)
                else:
                    resp = api.create_subject(payload)

                if resp.status_code in [200, 201]:
                    page.pop_dialog()
                    show_snack("✅ Materia guardada en la base de datos")
                    load_data()
                else:
                    detail = resp.json().get("detail", "Error al guardar la materia")
                    modal_error.value = str(detail)
                    modal_error.visible = True
                    page.update()
            except Exception as ex:
                modal_error.value = f"Error de conexión: {ex}"
                modal_error.visible = True
                page.update()

        subject_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title_text, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            content=ft.Container(
                content=ft.Column(
                    [
                        modal_error,
                        name_field,
                        credits_field,
                        ft.Text("Color Distintivo:", size=13, color=ft.Colors.with_opacity(0.8, ft.Colors.WHITE)),
                        color_row,
                    ],
                    spacing=14,
                    tight=True,
                ),
                width=380,
                padding=10,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(
                    "Guardar",
                    on_click=save_subject,
                    style=ft.ButtonStyle(
                        bgcolor=AcademixColors.CYAN_NEON,
                        color=ft.Colors.BLACK,
                        shape=ft.RoundedRectangleBorder(radius=10),
                    ),
                ),
            ],
        )
        page.show_dialog(subject_dialog)

    # ─── Validación de Límite y Apertura de Modal ─────────────────
    # ─── Validación de Límite y Apertura de Modal ─────────────────
    def check_and_open_eval_modal(subject_id: str):
        sub = next((s for s in current_subjects_cache if s["id"] == subject_id), None)
        if sub:
            max_evals = sub.get("max_evaluations")
            if not max_evals and state.current_user and state.current_user.get("settings"):
                max_evals = state.current_user["settings"].get("default_eval_count", 4 if is_student_high_school() else 5)
            if not max_evals:
                max_evals = 4 if is_student_high_school() else 5

            existing_evals = sub.get("evaluations", [])
            if is_student_high_school():
                # En liceo se valida por el lapso activo
                lapso_evals = [ev for ev in existing_evals if (ev.get("lapso_number", 1) or 1) == selected_lapso[0]]
                if len(lapso_evals) >= int(max_evals):
                    show_snack(f"Has alcanzado el límite de {max_evals} evaluaciones para el Lapso {selected_lapso[0]}", error=True)
                    return
            else:
                # En universidad se valida por el corte activo
                corte_evals = [ev for ev in existing_evals if min(3, max(1, int(ev.get("corte_number", 1) or 1))) == selected_corte[0]]
                if len(corte_evals) >= int(max_evals):
                    show_snack(f"Has alcanzado el límite de {max_evals} evaluaciones para el Corte {selected_corte[0]}", error=True)
                    return
        open_eval_modal(subject_id)

    # ─── Modal para Agregar / Editar Evaluación ───────────────────
    def open_eval_modal(subject_id: str, eval_to_edit=None):
        is_edit = eval_to_edit is not None
        title_text = "Editar Evaluación" if is_edit else "Nueva Evaluación"
        is_liceo = is_student_high_school()
        tot_lapsos = get_total_lapsos()

        current_sub = next((s for s in current_subjects_cache if s["id"] == subject_id), None)

        modal_error = ft.Text("", color=AcademixColors.ERROR, size=12, visible=False)

        # Dropdown de Lapso para Estudiantes de Liceo
        default_lapso_val = str(eval_to_edit.get("lapso_number", selected_lapso[0]) if is_edit else selected_lapso[0])
        lapso_dd = ft.Dropdown(
            label="Lapso Escolar",
            value=default_lapso_val,
            options=[ft.dropdown.Option(str(i), f"{i}° Lapso") for i in range(1, tot_lapsos + 1)],
            filled=True,
            bgcolor="#0F1E36",
            color=ft.Colors.WHITE,
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=AcademixColors.CYAN_NEON, width=1.4)),
            label_style=ft.TextStyle(color=AcademixColors.CYAN_NEON, size=12, weight=ft.FontWeight.BOLD),
            visible=is_liceo,
        )

        # Dropdown de Corte para Estudiantes Universitarios (3 Cortes: 30%, 30%, 40%)
        default_corte_val = str(min(3, max(1, int(eval_to_edit.get("corte_number", selected_corte[0]) if is_edit else selected_corte[0]))))
        corte_dd = ft.Dropdown(
            label="Corte Universitario",
            value=default_corte_val,
            options=[
                ft.dropdown.Option("1", "1° Corte (Vale 30% del Semestre)"),
                ft.dropdown.Option("2", "2° Corte (Vale 30% del Semestre)"),
                ft.dropdown.Option("3", "3° Corte (Vale 40% del Semestre)"),
            ],
            filled=True,
            bgcolor="#0F1E36",
            color=ft.Colors.WHITE,
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=AcademixColors.CYAN_NEON, width=1.4)),
            label_style=ft.TextStyle(color=AcademixColors.CYAN_NEON, size=12, weight=ft.FontWeight.BOLD),
            visible=not is_liceo,
        )

        name_field = ft.TextField(
            label="Nombre de la Evaluación",
            value=eval_to_edit.get("name", "") if is_edit else "",
            hint_text="Ej: Parcial 1, Taller Práctico, Tesis",
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=AcademixColors.CYAN_NEON, width=1.2)),
            color=ft.Colors.WHITE,
        )

        type_dd = ft.Dropdown(
            label="Tipo de Evaluación",
            value=eval_to_edit.get("eval_type", "exam") if is_edit else "exam",
            options=[
                ft.dropdown.Option("exam", "Examen / Parcial"),
                ft.dropdown.Option("quiz", "Quiz / Corto"),
                ft.dropdown.Option("project", "Proyecto / Trabajo"),
                ft.dropdown.Option("homework", "Tarea / Asignación"),
                ft.dropdown.Option("other", "Otro"),
            ],
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            color=ft.Colors.WHITE,
        )

        desc_field = ft.TextField(
            label="Tema / Contenido a Evaluar (Opcional)",
            value=eval_to_edit.get("description", "") if is_edit else "",
            hint_text="Ej: Capítulos 1 al 3, Dinámica y Leyes de Newton",
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            color=ft.Colors.WHITE,
        )

        weight_field = ft.TextField(
            label="Porcentaje de Peso (%)",
            value=str(eval_to_edit.get("weight_percent", 25)) if is_edit else "25",
            hint_text="Ej: 20, 25, 30",
            keyboard_type=ft.KeyboardType.NUMBER,
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=ft.Colors.with_opacity(0.3, ft.Colors.WHITE))),
            color=ft.Colors.WHITE,
        )

        initial_score = ""
        if is_edit and eval_to_edit.get("grade") and eval_to_edit["grade"].get("score") is not None:
            initial_score = str(eval_to_edit["grade"]["score"])

        score_field = ft.TextField(
            label="Nota Obtenida (Opcional si aún no se ha presentado)",
            value=initial_score,
            hint_text="Ej: 16.5 (dejar vacío si está pendiente)",
            keyboard_type=ft.KeyboardType.NUMBER,
            filled=True,
            bgcolor=ft.Colors.with_opacity(0.15, "#0D1B2A"),
            border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=ft.Colors.with_opacity(0.3, ft.Colors.WHITE))),
            color=ft.Colors.WHITE,
        )

        def save_eval(e):
            modal_error.visible = False
            name = name_field.value.strip() if name_field.value else ""
            if not name:
                modal_error.value = "El nombre de la evaluación es obligatorio"
                modal_error.visible = True
                page.update()
                return

            try:
                weight = float(weight_field.value or 0)
                if weight <= 0 or weight > 100:
                    modal_error.value = "La ponderación debe estar entre 1% y 100%"
                    modal_error.visible = True
                    page.update()
                    return
            except ValueError:
                modal_error.value = "Ponderación no válida"
                modal_error.visible = True
                page.update()
                return

            target_lapso_int = int(lapso_dd.value) if is_liceo else 1
            target_corte_int = int(corte_dd.value) if not is_liceo else 1

            # Validar que la sumatoria acumulada de ponderaciones no exceda el 100%
            if current_sub:
                if is_liceo:
                    existing_weight = sum(
                        ev.get("weight_percent", 0.0) for ev in current_sub.get("evaluations", [])
                        if (ev.get("lapso_number", 1) or 1) == target_lapso_int and not (is_edit and ev["id"] == eval_to_edit["id"])
                    )
                else:
                    existing_weight = sum(
                        ev.get("weight_percent", 0.0) for ev in current_sub.get("evaluations", [])
                        if min(3, max(1, int(ev.get("corte_number", 1) or 1))) == target_corte_int and not (is_edit and ev["id"] == eval_to_edit["id"])
                    )

                max_allowed = 100.0 if is_liceo else UNIVERSITY_CORTE_WEIGHTS[target_corte_int]
                if existing_weight + weight > max_allowed:
                    scope_label = f"en el Lapso {target_lapso_int}" if is_liceo else f"en el Corte {target_corte_int}"
                    modal_error.value = f"La ponderación acumulada ({existing_weight + weight:.1f}%) {scope_label} excedería el {max_allowed:.0f}% permitido."
                    modal_error.visible = True
                    page.update()
                    return

            # Validar escala de notas institucional
            max_scale = 20.0
            if state.current_user and state.current_user.get("settings"):
                max_scale = float(state.current_user["settings"].get("max_grade", 20.0))

            score = None
            if score_field.value and score_field.value.strip() != "":
                try:
                    score = float(score_field.value.strip())
                    if score < 0 or score > max_scale:
                        modal_error.value = f"La nota debe estar entre 0 y {max_scale:.1f}"
                        modal_error.visible = True
                        page.update()
                        return
                except ValueError:
                    modal_error.value = "La nota debe ser un número válido"
                    modal_error.visible = True
                    page.update()
                    return

            payload = {
                "name": name,
                "description": desc_field.value.strip() if desc_field.value else None,
                "eval_type": type_dd.value,
                "weight_percent": weight,
                "score": score,
                "lapso_number": target_lapso_int,
                "corte_number": target_corte_int,
            }

            try:
                if is_edit:
                    resp = api.update_evaluation(eval_to_edit["id"], payload)
                else:
                    resp = api.create_evaluation(subject_id, payload)

                if resp.status_code in [200, 201]:
                    saved_eval = resp.json()
                    page.pop_dialog()
                    show_snack("✅ Evaluación guardada en la base de datos")
                    sub = next((s for s in current_subjects_cache if s["id"] == subject_id), None)
                    if sub:
                        if is_edit:
                            sub["evaluations"] = [saved_eval if ev["id"] == eval_to_edit["id"] else ev for ev in sub.get("evaluations", [])]
                        else:
                            sub["evaluations"] = sub.get("evaluations", []) + [saved_eval]
                        recalculate_subject_metrics_locally(sub)
                        if subject_id in subject_cards_map:
                            subject_cards_map[subject_id].content = build_subject_card(sub)
                            subject_cards_map[subject_id].update()
                        else:
                            load_data()
                    else:
                        load_data()
                else:
                    detail = resp.json().get("detail", "Error al guardar la evaluación")
                    modal_error.value = str(detail)
                    modal_error.visible = True
                    page.update()
            except Exception as ex:
                modal_error.value = f"Error de conexión: {ex}"
                modal_error.visible = True
                page.update()

        modal_controls = [
            modal_error,
        ]
        if is_liceo:
            modal_controls.append(lapso_dd)
        else:
            modal_controls.append(corte_dd)
        modal_controls.extend([
            name_field,
            desc_field,
            type_dd,
            weight_field,
            score_field,
        ])

        eval_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title_text, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            content=ft.Container(
                content=ft.Column(
                    modal_controls,
                    spacing=14,
                    tight=True,
                ),
                width=380,
                padding=10,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(
                    "Guardar",
                    on_click=save_eval,
                    style=ft.ButtonStyle(
                        bgcolor=AcademixColors.CYAN_NEON,
                        color=ft.Colors.BLACK,
                        shape=ft.RoundedRectangleBorder(radius=10),
                    ),
                ),
            ],
        )
        page.show_dialog(eval_dialog)

    def confirm_delete_subject(subject_id: str, name: str):
        def delete(e):
            try:
                resp = api.delete_subject(subject_id)
                page.pop_dialog()
                if resp.status_code == 200:
                    show_snack(f"Materia '{name}' eliminada correctamente")
                    load_data()
                else:
                    show_snack("Error al eliminar la materia", error=True)
            except Exception as ex:
                page.pop_dialog()
                show_snack(f"Error: {ex}", error=True)

        del_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("¿Eliminar Materia?"),
            content=ft.Text(f"Se borrará '{name}' y todas sus evaluaciones registradas."),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(
                    "Eliminar",
                    style=ft.ButtonStyle(bgcolor=AcademixColors.ERROR, color=ft.Colors.WHITE),
                    on_click=delete,
                ),
            ],
        )
        page.show_dialog(del_dialog)

    def confirm_delete_eval(sub_id: str, eval_id: str, name: str):
        def delete(e):
            try:
                resp = api.delete_evaluation(eval_id)
                page.pop_dialog()
                if resp.status_code in [200, 204]:
                    sub = next((s for s in current_subjects_cache if s["id"] == sub_id), None)
                    if sub:
                        sub["evaluations"] = [ev for ev in sub.get("evaluations", []) if ev["id"] != eval_id]
                        recalculate_subject_metrics_locally(sub)
                        if sub_id in subject_cards_map:
                            subject_cards_map[sub_id].content = build_subject_card(sub)
                            subject_cards_map[sub_id].update()
                    show_snack(f"Evaluación '{name}' eliminada correctamente")
                else:
                    show_snack("Error al eliminar la evaluación", error=True)
            except Exception as ex:
                page.pop_dialog()
                show_snack(f"Error: {ex}", error=True)

        del_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("¿Eliminar Evaluación?", weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            content=ft.Text(f"¿Estás seguro de eliminar '{name}'?", color=ft.Colors.with_opacity(0.85, ft.Colors.WHITE)),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(
                    "Eliminar",
                    style=ft.ButtonStyle(bgcolor=ft.Colors.RED_ACCENT, color=ft.Colors.WHITE),
                    on_click=delete,
                ),
            ],
        )
        page.show_dialog(del_dialog)

    # ─── Construcción de Tarjeta Individual de Materia ───────────
    def build_subject_card(sub):
        recalculate_subject_metrics_locally(sub)
        sub_color = sub.get("color_hex") or AcademixColors.CYAN_NEON
        sub_id = sub["id"]
        evals = sub.get("evaluations", [])
        is_liceo = is_student_high_school()
        tot_lapsos = get_total_lapsos()

        # Métricas del Motor de Cálculo Adaptativo
        accum_pts = sub.get("accumulated_points", 0.0)
        accum_pct = sub.get("accumulated_percent", 0.0)
        max_scale = sub.get("max_scale", 20.0)
        passing_grade = sub.get("passing_grade", 10.0)
        points_needed = sub.get("points_needed_to_pass", 0.0)
        is_passed = sub.get("is_passed", False)
        max_possible = sub.get("max_possible_grade", max_scale)
        req_avg = sub.get("required_average_remaining")

        # Badge de Puntos Reales sobre 20
        lapso_prefix = f"Lapso {selected_lapso[0]}: " if is_liceo else ""
        curr_avg_norm = (accum_pts / (accum_pct / 100.0)) if accum_pct > 0 else 0.0
        if accum_pct > 0:
            if is_passed:
                avg_badge_text = f"⭐ {lapso_prefix}{accum_pts:.2f} / {int(max_scale)} pts (¡Aprobado!)"
                avg_color = AcademixColors.SUCCESS
            elif max_possible < passing_grade:
                avg_badge_text = f"❌ {lapso_prefix}{accum_pts:.2f} / {int(max_scale)} pts (Reprobado)"
                avg_color = AcademixColors.ERROR
            elif curr_avg_norm >= passing_grade:
                avg_badge_text = f"🔥 {lapso_prefix}{accum_pts:.2f} / {int(max_scale)} pts (Faltan {points_needed:.2f})"
                avg_color = AcademixColors.CYAN_NEON
            else:
                avg_badge_text = f"⚠️ {lapso_prefix}{accum_pts:.2f} / {int(max_scale)} pts (Faltan {points_needed:.2f})"
                avg_color = AcademixColors.WARNING
        else:
            avg_badge_text = f"{lapso_prefix}0.00 / {int(max_scale)} pts"
            avg_color = ft.Colors.with_opacity(0.6, ft.Colors.WHITE)

        # Texto descriptivo de proyección
        period_term = f"el Lapso {selected_lapso[0]}" if is_liceo else "la materia"
        if is_passed:
            projection_desc = f"🎉 ¡Objetivo superado! Ya acumulaste {accum_pts:.2f} de los {int(passing_grade)} puntos requeridos para {period_term}."
            desc_color = AcademixColors.SUCCESS
        elif max_possible < passing_grade:
            projection_desc = f"⚠️ Matemáticamente reprobado. Máximo alcanzable: {max_possible:.2f} pts en el {100 - accum_pct:.0f}% restante de {period_term}."
            desc_color = AcademixColors.ERROR
        else:
            req_txt = f" | Requiere promedio de {req_avg:.2f} pts en lo pendiente" if (req_avg is not None and req_avg > 0) else ""
            projection_desc = f"Faltan {points_needed:.2f} pts para aprobar ({int(passing_grade)} pts). Máx alcanzable: {max_possible:.2f} pts{req_txt}."
            desc_color = ft.Colors.with_opacity(0.85, ft.Colors.WHITE)

        # Barra de puntos ganados sobre 20
        pts_flex = max(1, int((accum_pts / max_scale) * 100)) if accum_pts > 0 else 0
        empty_flex = max(1, 100 - pts_flex)

        # Filtrar evaluaciones del lapso o corte seleccionado
        if is_liceo:
            display_evals = [ev for ev in evals if int(ev.get("lapso_number", 1)) == selected_lapso[0]]
        else:
            display_evals = [ev for ev in evals if min(3, max(1, int(ev.get("corte_number", 1) or 1))) == selected_corte[0]]

        # Construir lista de evaluaciones con aporte a la definitiva
        eval_rows = []
        if display_evals:
            for ev in display_evals:
                ev_id = ev["id"]
                grade_obj = ev.get("grade")
                score_val = grade_obj.get("score") if grade_obj else None
                weight = ev.get("weight_percent", 0.0)
                topic = ev.get("description")

                if score_val is not None:
                    pts_contrib = round(score_val * (weight / 100.0), 2)
                    score_pill = ft.Container(
                        content=ft.Text(f"{score_val:.1f} / {int(max_scale)}", size=12, weight=ft.FontWeight.BOLD, color=AcademixColors.SUCCESS if score_val >= passing_grade else AcademixColors.ERROR),
                        bgcolor=ft.Colors.with_opacity(0.15, AcademixColors.SUCCESS if score_val >= passing_grade else AcademixColors.ERROR),
                        padding=ft.Padding(8, 4, 8, 4),
                        border_radius=8,
                    )
                    contrib_pill = ft.Container(
                        content=ft.Text(f"+{pts_contrib:.2f} pts", size=11, weight=ft.FontWeight.BOLD, color=AcademixColors.CYAN_NEON),
                        bgcolor=ft.Colors.with_opacity(0.18, AcademixColors.CYAN_NEON),
                        padding=ft.Padding(8, 4, 8, 4),
                        border_radius=8,
                        tooltip="Puntos ganados aportados a la nota final",
                    )
                else:
                    potential = round(max_scale * (weight / 100.0), 2)
                    score_pill = ft.Container(
                        content=ft.Text("Pendiente", size=12, color=AcademixColors.WARNING),
                        bgcolor=ft.Colors.with_opacity(0.15, AcademixColors.WARNING),
                        padding=ft.Padding(8, 4, 8, 4),
                        border_radius=8,
                    )
                    contrib_pill = ft.Container(
                        content=ft.Text(f"Hasta +{potential:.2f} pts", size=11, color=ft.Colors.with_opacity(0.65, ft.Colors.WHITE)),
                        bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.WHITE),
                        padding=ft.Padding(8, 4, 8, 4),
                        border_radius=8,
                        tooltip="Puntos máximos en juego",
                    )

                eval_row = ft.Container(
                    content=ft.Column(
                        [
                            # Fila 1: Icono + Título de la evaluación + Botones de Acción (Editar y Eliminar)
                            ft.Row(
                                [
                                    ft.Row(
                                        [
                                            ft.Icon(ft.Icons.FACT_CHECK_OUTLINED, size=16, color=sub_color),
                                            ft.Text(ev["name"], size=14, weight=ft.FontWeight.W_600, color=ft.Colors.WHITE, expand=True),
                                        ],
                                        spacing=8,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        expand=True,
                                    ),
                                    ft.Row(
                                        [
                                            ft.IconButton(
                                                icon=ft.Icons.EDIT_OUTLINED,
                                                icon_size=18,
                                                icon_color=AcademixColors.CYAN_NEON,
                                                tooltip="Modificar nota o evaluación",
                                                padding=4,
                                                on_click=lambda _, s_id=sub_id, e_obj=ev: open_eval_modal(s_id, e_obj),
                                            ),
                                            ft.IconButton(
                                                icon=ft.Icons.DELETE_OUTLINE,
                                                icon_size=18,
                                                icon_color=AcademixColors.ERROR,
                                                tooltip="Eliminar evaluación",
                                                padding=4,
                                                on_click=lambda _, s_id=sub_id, e_id=ev_id, e_name=ev["name"]: confirm_delete_eval(s_id, e_id, e_name),
                                            ),
                                        ],
                                        spacing=0,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            # Fila 2: Chips adaptativos de Ponderación, Nota y Puntos Aportados
                            ft.Row(
                                [
                                    ft.Container(
                                        content=ft.Text(f"Peso: {weight:.0f}%", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.with_opacity(0.9, ft.Colors.WHITE)),
                                        bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.WHITE),
                                        padding=ft.Padding(8, 4, 8, 4),
                                        border_radius=8,
                                    ),
                                    score_pill,
                                    contrib_pill,
                                ],
                                spacing=8,
                                wrap=True,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            # Fila 3: Descripción de la evaluación con ubicación estilizada
                            *(
                                [
                                    ft.Container(
                                        content=ft.Row(
                                            [
                                                ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=13, color=ft.Colors.with_opacity(0.5, ft.Colors.WHITE)),
                                                ft.Text(topic, size=11, color=ft.Colors.with_opacity(0.75, ft.Colors.WHITE), italic=True, expand=True),
                                            ],
                                            spacing=6,
                                            vertical_alignment=ft.CrossAxisAlignment.START,
                                        ),
                                        padding=ft.Padding(10, 6, 10, 6),
                                        border_radius=8,
                                        bgcolor=ft.Colors.with_opacity(0.06, ft.Colors.WHITE),
                                        border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.WHITE)),
                                    )
                                ]
                                if topic
                                else []
                            ),
                        ],
                        spacing=8,
                    ),
                    padding=ft.Padding(14, 12, 14, 12),
                    border_radius=12,
                    bgcolor=ft.Colors.with_opacity(0.16, "#0D1B2A"),
                    border=ft.Border.all(1, ft.Colors.with_opacity(0.1, ft.Colors.WHITE)),
                )
                eval_rows.append(eval_row)
        else:
            no_evals_msg = (
                f"No has registrado evaluaciones en el Lapso {selected_lapso[0]} para esta materia. Haz clic en '+ Evaluación' para agregar la primera."
                if is_liceo
                else f"No has registrado evaluaciones en el Corte {selected_corte[0]} para esta materia. Haz clic en '+ Evaluación' para agregar la primera."
            )
            eval_rows.append(
                ft.Text(
                    no_evals_msg,
                    size=12,
                    color=ft.Colors.with_opacity(0.5, ft.Colors.WHITE),
                    italic=True,
                )
            )

        # Elementos adicionales específicos para Estudiante de Liceo
        liceo_header_controls = []
        if is_liceo:
            # Resumen de Lapsos de esta materia
            lapsos_chips = []
            for item in sub.get("lapsos_summary", []):
                l_num = item["lapso"]
                l_pts = item["accumulated_points"]
                l_pct = item["evaluated_percent"]
                is_selected = (l_num == selected_lapso[0])
                
                chip_label = f"Lapso {l_num}: {l_pts:.1f} pts" if l_pct > 0 else f"Lapso {l_num}: Sin notas"
                chip_border_col = AcademixColors.CYAN_NEON if is_selected else ft.Colors.with_opacity(0.25, ft.Colors.WHITE)
                chip_text_col = AcademixColors.CYAN_NEON if is_selected else (AcademixColors.SUCCESS if l_pts >= passing_grade else ft.Colors.with_opacity(0.8, ft.Colors.WHITE))
                
                def on_chip_click(e, ln=l_num):
                    selected_lapso[0] = ln
                    render_lapso_bar()
                    render_subjects(current_subjects_cache)
                    try:
                        page.update()
                    except Exception:
                        pass

                lapsos_chips.append(
                    ft.Container(
                        content=ft.Text(chip_label, size=11, weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.NORMAL, color=chip_text_col),
                        bgcolor=ft.Colors.with_opacity(0.2 if is_selected else 0.08, AcademixColors.CYAN_NEON if is_selected else ft.Colors.WHITE),
                        border=ft.Border.all(1.5 if is_selected else 1, chip_border_col),
                        border_radius=8,
                        padding=ft.Padding(8, 4, 8, 4),
                        tooltip=f"Ver evaluaciones del Lapso {l_num} ({l_pct:.0f}% evaluado)",
                        on_click=on_chip_click,
                    )
                )

            # Badge de Definitiva Anual
            annual_def = sub.get("annual_definitiva")
            lapsos_evaluados = len([item for item in sub.get("lapsos_summary", []) if item.get("grade") is not None])
            if annual_def is not None:
                def_text = f"Definitiva Anual: {annual_def:.2f} / {int(max_scale)} pts ({lapsos_evaluados} de {tot_lapsos} lapsos evaluados)"
                def_col = AcademixColors.SUCCESS if annual_def >= passing_grade else AcademixColors.ERROR
            else:
                def_text = f"Definitiva Anual: En progreso (0 de {tot_lapsos} lapsos evaluados)"
                def_col = ft.Colors.with_opacity(0.7, ft.Colors.WHITE)

            annual_badge = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.SCHOOL, size=14, color=def_col),
                        ft.Text(def_text, size=11, weight=ft.FontWeight.BOLD, color=def_col),
                    ],
                    spacing=6,
                ),
                bgcolor=ft.Colors.with_opacity(0.14, def_col),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.35, def_col)),
                border_radius=8,
                padding=ft.Padding(8, 4, 8, 4),
            )

            liceo_header_controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text("Rendimiento del Año Escolar:", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.with_opacity(0.7, ft.Colors.WHITE)),
                                    annual_badge,
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                wrap=True,
                            ),
                            ft.Row(lapsos_chips, spacing=6, wrap=True),
                        ],
                        spacing=6,
                    ),
                    padding=ft.Padding(10, 8, 10, 8),
                    border_radius=10,
                    bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.BLACK),
                )
            )
        else:
            # Resumen de los 3 Cortes Universitarios (30% / 30% / 40%)
            cortes_chips = []
            for item in sub.get("cortes_summary", []) or []:
                c_num = item["corte"]
                c_w = int(item.get("weight_percent", UNIVERSITY_CORTE_WEIGHTS.get(c_num, 30)))
                c_max_pts = item.get("max_points", round(max_scale * (c_w / 100.0), 2))
                c_w_pts = item.get("weighted_points", 0.0)
                c_grade = item.get("grade")
                c_pct = item.get("evaluated_percent", 0.0)
                is_selected = (c_num == selected_corte[0])

                chip_label = f"C{c_num} ({c_w}%): {c_w_pts:.2f}/{c_max_pts:.0f} pts" if c_pct > 0 else f"C{c_num} ({c_w}%): Sin notas"
                chip_border_col = AcademixColors.CYAN_NEON if is_selected else ft.Colors.with_opacity(0.25, ft.Colors.WHITE)
                chip_text_col = AcademixColors.CYAN_NEON if is_selected else (AcademixColors.SUCCESS if (c_grade is not None and c_grade >= passing_grade) else ft.Colors.with_opacity(0.8, ft.Colors.WHITE))

                def on_corte_chip_click(e, cn=c_num):
                    selected_corte[0] = cn
                    for s_item in current_subjects_cache:
                        recalculate_subject_metrics_locally(s_item)
                    render_lapso_bar()
                    render_subjects(current_subjects_cache)
                    try:
                        page.update()
                    except Exception:
                        pass

                cortes_chips.append(
                    ft.Container(
                        content=ft.Text(chip_label, size=11, weight=ft.FontWeight.BOLD if is_selected else ft.FontWeight.NORMAL, color=chip_text_col),
                        bgcolor=ft.Colors.with_opacity(0.2 if is_selected else 0.08, AcademixColors.CYAN_NEON if is_selected else ft.Colors.WHITE),
                        border=ft.Border.all(1.5 if is_selected else 1, chip_border_col),
                        border_radius=8,
                        padding=ft.Padding(8, 4, 8, 4),
                        tooltip=f"Ver evaluaciones del {c_num}° Corte ({c_pct:.0f}% del corte evaluado)",
                        on_click=on_corte_chip_click,
                    )
                )

            sem_def = sub.get("semester_definitiva")
            sem_pct = sub.get("semester_evaluated_percent") or 0.0
            if sem_def is not None:
                sem_text = f"Definitiva Semestre: {sem_def:.2f} / {int(max_scale)} pts ({sem_pct:.0f}% evaluado)"
                sem_col = AcademixColors.SUCCESS if sem_def >= passing_grade else AcademixColors.CYAN_NEON
            else:
                sem_text = f"Definitiva Semestre: En progreso (0% de 100%)"
                sem_col = ft.Colors.with_opacity(0.7, ft.Colors.WHITE)

            semester_badge = ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.SCHOOL, size=14, color=sem_col),
                        ft.Text(sem_text, size=11, weight=ft.FontWeight.BOLD, color=sem_col),
                    ],
                    spacing=6,
                ),
                bgcolor=ft.Colors.with_opacity(0.14, sem_col),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.35, sem_col)),
                border_radius=8,
                padding=ft.Padding(8, 4, 8, 4),
            )

            liceo_header_controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text("Cortes del Semestre (30% / 30% / 40%):", size=11, weight=ft.FontWeight.BOLD, color=ft.Colors.with_opacity(0.7, ft.Colors.WHITE)),
                                    semester_badge,
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                wrap=True,
                            ),
                            ft.Row(cortes_chips, spacing=6, wrap=True),
                        ],
                        spacing=6,
                    ),
                    padding=ft.Padding(10, 8, 10, 8),
                    border_radius=10,
                    bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.BLACK),
                )
            )

        # Tarjeta de la Materia
        add_eval_label = f"Evaluación (L{selected_lapso[0]})" if is_liceo else f"Evaluación (C{selected_corte[0]})"

        card = ft.Container(
            content=ft.Column(
                [
                    # Cabecera de la Materia (Arquitectura Mobile-First en 2 filas limpias)
                    ft.Column(
                        [
                            # Fila 1: Color de la materia + Nombre + Botones de Acción
                            ft.Row(
                                [
                                    ft.Row(
                                        [
                                            ft.Container(width=6, height=22, bgcolor=sub_color, border_radius=3),
                                            ft.Text(sub["name"], size=16, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                                        ],
                                        spacing=8,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        expand=True,
                                    ),
                                    ft.Row(
                                        [
                                            ft.IconButton(
                                                icon=ft.Icons.EDIT_OUTLINED,
                                                icon_color=AcademixColors.CYAN_NEON,
                                                icon_size=18,
                                                padding=4,
                                                tooltip="Editar Materia",
                                                on_click=lambda _, s_obj=sub: open_subject_modal(s_obj),
                                            ),
                                            ft.IconButton(
                                                icon=ft.Icons.DELETE_OUTLINE,
                                                icon_color=AcademixColors.ERROR,
                                                icon_size=18,
                                                padding=4,
                                                tooltip="Eliminar Materia",
                                                on_click=lambda _, s_id=sub_id, s_name=sub["name"]: confirm_delete_subject(s_id, s_name),
                                            ),
                                        ],
                                        spacing=0,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            # Fila 2: Badges (Créditos UC/Horas + Estado de Calificación / Promedio)
                            ft.Row(
                                [
                                    ft.Container(
                                        content=ft.Text(f"{sub.get('credits', 0)} {'Horas' if is_liceo else 'UC'}", size=10, weight=ft.FontWeight.W_600, color=ft.Colors.WHITE),
                                        bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.WHITE),
                                        padding=ft.Padding(8, 3, 8, 3),
                                        border_radius=6,
                                    ),
                                    ft.Container(
                                        content=ft.Text(avg_badge_text, size=11, weight=ft.FontWeight.BOLD, color=avg_color),
                                        bgcolor=ft.Colors.with_opacity(0.14, avg_color),
                                        padding=ft.Padding(10, 3, 10, 3),
                                        border_radius=8,
                                        border=ft.Border.all(1, ft.Colors.with_opacity(0.35, avg_color)),
                                    ),
                                ],
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            ),
                            *liceo_header_controls,
                        ],
                        spacing=8,
                    ),
                    # Barra de Progreso de Puntos Reales Ganados
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(f"Puntos Ganados ({'Lapso ' + str(selected_lapso[0]) if is_liceo else 'Semestre'}): {accum_pts:.2f} / {int(max_scale)} pts", size=12, weight=ft.FontWeight.BOLD, color=AcademixColors.CYAN_NEON),
                                    ft.Text(f"Evaluado: {accum_pct:.0f}% de 100%", size=11, color=ft.Colors.with_opacity(0.7, ft.Colors.WHITE)),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            ft.Container(
                                content=ft.Row(
                                    [
                                        ft.Container(
                                            gradient=ft.LinearGradient(
                                                colors=[sub_color, AcademixColors.SUCCESS if is_passed else AcademixColors.CYAN_NEON]
                                            ),
                                            height=6,
                                            border_radius=3,
                                            shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.4, sub_color)),
                                            expand=pts_flex if pts_flex > 0 else 1,
                                        ),
                                        ft.Container(
                                            bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.WHITE),
                                            height=6,
                                            border_radius=3,
                                            expand=empty_flex,
                                        ),
                                    ] if pts_flex > 0 else [
                                        ft.Container(
                                            bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.WHITE),
                                            height=6,
                                            border_radius=3,
                                            expand=100,
                                        )
                                    ],
                                    spacing=0,
                                ),
                            ),
                            ft.Text(projection_desc, size=11, color=desc_color),
                        ],
                        spacing=6,
                    ),
                    ft.Divider(color=ft.Colors.with_opacity(0.1, ft.Colors.WHITE), height=14),
                    # Sub-sección de Evaluaciones
                    ft.Row(
                        [
                            ft.Text(f"Evaluaciones ({'Lapso ' + str(selected_lapso[0]) if is_liceo else 'Corte ' + str(selected_corte[0])}):", size=13, weight=ft.FontWeight.W_600, color=ft.Colors.with_opacity(0.85, ft.Colors.WHITE)),
                            ft.TextButton(
                                add_eval_label,
                                icon=ft.Icons.ADD,
                                on_click=lambda _, s_id=sub_id: check_and_open_eval_modal(s_id),
                                style=ft.ButtonStyle(color=AcademixColors.CYAN_NEON),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Column(eval_rows, spacing=8),
                ],
                spacing=12,
            ),
            padding=20,
            border_radius=18,
            bgcolor=ft.Colors.with_opacity(0.24, "#0D1B2A"),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.15, ft.Colors.WHITE)),
            shadow=ft.BoxShadow(blur_radius=16, color=ft.Colors.with_opacity(0.3, ft.Colors.BLACK), offset=ft.Offset(0, 6)),
        )
        return card

    # ─── Renderizado de Materias y Evaluaciones ──────────────────
    def render_subjects(subjects):
        subjects_container.controls.clear()
        subject_cards_map.clear()

        if not subjects:
            # Estado Vacío Elegante (Sin Materias Reales aún)
            empty_state = ft.Container(
                content=ft.Column(
                    [
                        ft.Container(
                            content=ft.Icon(ft.Icons.AUTO_STORIES_OUTLINED, size=54, color=AcademixColors.CYAN_NEON),
                            padding=16,
                            border_radius=30,
                            bgcolor=ft.Colors.with_opacity(0.12, AcademixColors.CYAN_NEON),
                        ),
                        ft.Text("Aún no tienes materias registradas", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                        ft.Text(
                            "Comienza agregando las materias que estás cursando este año o periodo escolar.\nPodrás registrar tus evaluaciones por cada lapso y calcular tu definitiva automáticamente.",
                            size=13,
                            color=ft.Colors.with_opacity(0.7, ft.Colors.WHITE),
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Container(height=8),
                        ft.FilledButton(
                            "+ Agregar Mi Primera Materia",
                            icon=ft.Icons.ADD_ROUNDED,
                            on_click=lambda _: open_subject_modal(),
                            style=ft.ButtonStyle(
                                bgcolor=AcademixColors.CYAN_NEON,
                                color=ft.Colors.BLACK,
                                padding=ft.Padding(20, 14, 20, 14),
                                shape=ft.RoundedRectangleBorder(radius=12),
                            ),
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=12,
                ),
                padding=50,
                border_radius=22,
                bgcolor=ft.Colors.with_opacity(0.2, "#0D1B2A"),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.15, ft.Colors.WHITE)),
                alignment=ft.Alignment.CENTER,
            )
            subjects_container.controls.append(empty_state)
            return

        # Si hay materias, renderizamos cada tarjeta de materia
        for sub in subjects:
            card_container = ft.Container(content=build_subject_card(sub))
            subject_cards_map[sub["id"]] = card_container
            subjects_container.controls.append(card_container)

    # Cargar datos al iniciar
    load_data()

    return ft.Column(
        [
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text("Notas & Asignaturas 📝", size=19, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                            ft.Text("Gestión escolar por lapsos y definitiva anual" if is_student_high_school() else "Gestión universitaria por 3 cortes (30% / 30% / 40%)", size=12, color=ft.Colors.with_opacity(0.6, ft.Colors.WHITE)),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.FilledButton(
                        "Materia",
                        icon=ft.Icons.ADD_ROUNDED,
                        on_click=lambda _: open_subject_modal(),
                        style=ft.ButtonStyle(
                            bgcolor=AcademixColors.CYAN_NEON,
                            color=ft.Colors.BLACK,
                            shape=ft.RoundedRectangleBorder(radius=10),
                            padding=ft.Padding(12, 8, 12, 8),
                        ),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Container(height=10),
            lapso_bar_container,
            ft.Container(height=8),
            loading_ring,
            subjects_container,
            ft.Container(height=20),
            build_copyright_footer(page),
            ft.Container(height=20),
        ],
        spacing=0,
    )

