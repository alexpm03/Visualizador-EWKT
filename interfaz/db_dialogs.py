from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QInputDialog,
    QVBoxLayout,
    QWidget,
    QAbstractItemView,
)

from core.conexionBD import (
    borrar_db_profile,
    cargar_config_json,
    cargar_db_config,
    conectar_bd_config,
    get_db_active_profile,
    guardar_config_json,
    guardar_db_config,
    guardar_db_profile,
    listar_db_profiles,
    set_db_active_profile,
)
from core.schema_introspect import listar_columnas, listar_schemas, listar_tablas


@dataclass
class DbConfig:
    host: str
    port: int
    user: str
    password: str
    dbname: str

    def to_psycopg2_kwargs(self) -> dict:
        return {
            "host": self.host,
            "port": int(self.port),
            "user": self.user,
            "password": self.password,
            "dbname": self.dbname,
        }


class DbConfigDialog(QDialog):
    connection_applied = Signal(object)  # DbConfig

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Conexión a Base de Datos")
        self.setModal(False)
        self.setWindowModality(Qt.NonModal)
        self.resize(720, 420)

        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        self._tab_connection = QWidget()
        self._tab_profiles = QWidget()
        self.tabs.addTab(self._tab_connection, "Conexión")
        self.tabs.addTab(self._tab_profiles, "Perfiles")

        self._build_connection_tab()
        self._build_profiles_tab()

        self._set_status_line()

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

    def _build_connection_tab(self):
        layout = QVBoxLayout(self._tab_connection)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        form_widget = QWidget()
        form = QFormLayout(form_widget)

        current = cargar_db_config()
        self.txt_host = QLineEdit(str(current.get("host", "")))
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(int(current.get("port", 5432)))
        self.txt_user = QLineEdit(str(current.get("user", "")))
        self.txt_password = QLineEdit(str(current.get("password", "")))
        self.txt_password.setEchoMode(QLineEdit.Password)
        self.txt_dbname = QLineEdit(str(current.get("dbname", "")))
        self.chk_save_password = QCheckBox("Guardar password en config.json")
        self.chk_save_password.setChecked(False)

        form.addRow("Host", self.txt_host)
        form.addRow("Puerto", self.spin_port)
        form.addRow("Usuario", self.txt_user)
        form.addRow("Password", self.txt_password)
        form.addRow("Base de datos", self.txt_dbname)
        form.addRow("", self.chk_save_password)

        layout.addWidget(form_widget)

        row = QHBoxLayout()
        self.btn_test = QPushButton("Probar conexión")
        self.btn_apply = QPushButton("Guardar y conectar")
        self.btn_test.clicked.connect(self._on_test)
        self.btn_apply.clicked.connect(self._on_apply)
        row.addStretch(1)
        row.addWidget(self.btn_test)
        row.addWidget(self.btn_apply)
        layout.addLayout(row)
        layout.addStretch(1)

    def _build_profiles_tab(self):
        layout = QHBoxLayout(self._tab_profiles)

        left = QVBoxLayout()
        self.lbl_profiles = QLabel("Perfiles guardados")
        left.addWidget(self.lbl_profiles)
        self.list_profiles = QListWidget()
        left.addWidget(self.list_profiles, 1)

        btns = QHBoxLayout()
        self.btn_profile_add = QPushButton("Añadir")
        self.btn_profile_rename = QPushButton("Renombrar")
        self.btn_profile_delete = QPushButton("Borrar")
        btns.addWidget(self.btn_profile_add)
        btns.addWidget(self.btn_profile_rename)
        btns.addWidget(self.btn_profile_delete)
        left.addLayout(btns)

        btns2 = QHBoxLayout()
        self.btn_profile_load = QPushButton("Cargar en campos")
        self.btn_profile_save = QPushButton("Guardar perfil desde campos")
        self.btn_profile_activate = QPushButton("Activar y conectar")
        btns2.addWidget(self.btn_profile_load)
        btns2.addWidget(self.btn_profile_save)
        btns2.addWidget(self.btn_profile_activate)
        left.addLayout(btns2)

        layout.addLayout(left, 1)

        right = QVBoxLayout()
        right.addWidget(QLabel("Notas"))
        self.txt_notes = QTextEdit()
        self.txt_notes.setReadOnly(True)
        self.txt_notes.setPlainText(
            "- Activar un perfil intentará conectarse con sus datos.\n"
            "- Si el perfil no tiene password guardado, se pedirá al activar.\n"
            "- El password solo se guarda si lo marcas en la pestaña Conexión."
        )
        right.addWidget(self.txt_notes, 1)
        layout.addLayout(right, 1)

        self.btn_profile_add.clicked.connect(self._on_profile_add)
        self.btn_profile_rename.clicked.connect(self._on_profile_rename)
        self.btn_profile_delete.clicked.connect(self._on_profile_delete)
        self.btn_profile_load.clicked.connect(self._on_profile_load)
        self.btn_profile_save.clicked.connect(self._on_profile_save_from_fields)
        self.btn_profile_activate.clicked.connect(self._on_profile_activate)

        self._refresh_profiles()

    def _set_status_line(self):
        active = get_db_active_profile()
        if active:
            self.lbl_status.setText(f"Perfil activo: {active}")
        else:
            self.lbl_status.setText("Perfil activo: (ninguno)  |  Usando sección 'database' de config.json")

    def _refresh_profiles(self):
        perfiles = listar_db_profiles()
        active = get_db_active_profile()
        self.list_profiles.clear()
        for name in sorted(perfiles.keys()):
            self.list_profiles.addItem(name)
        if active:
            matches = self.list_profiles.findItems(active, Qt.MatchExactly)
            if matches:
                self.list_profiles.setCurrentItem(matches[0])

    def get_config(self) -> DbConfig:
        return DbConfig(
            host=self.txt_host.text().strip(),
            port=int(self.spin_port.value()),
            user=self.txt_user.text().strip(),
            password=self.txt_password.text(),
            dbname=self.txt_dbname.text().strip(),
        )

    def _validate_basic(self, config: DbConfig) -> bool:
        if not config.host or not config.user or not config.dbname:
            QMessageBox.warning(self, "Aviso", "Host, Usuario y Base de datos son obligatorios.")
            return False
        return True

    def _on_test(self):
        config = self.get_config()
        if not self._validate_basic(config):
            return

        try:
            conn = conectar_bd_config(config.to_psycopg2_kwargs())
            conn.close()
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo conectar:\n{exc}")
            return
        QMessageBox.information(self, "OK", "Conexión correcta.")

    def _on_apply(self):
        config = self.get_config()
        if not self._validate_basic(config):
            return

        try:
            conn = conectar_bd_config(config.to_psycopg2_kwargs())
            conn.close()
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo conectar con la configuración indicada:\n{exc}")
            return

        to_save = config.to_psycopg2_kwargs()
        if not self.chk_save_password.isChecked():
            to_save.pop("password", None)
        try:
            guardar_db_config(to_save)
        except Exception as exc:
            QMessageBox.warning(self, "Aviso", f"Conectado, pero no se pudo guardar config.json:\n{exc}")
        self.connection_applied.emit(config)
        QMessageBox.information(self, "OK", "Conexión actualizada.")
        self._refresh_profiles()
        self._set_status_line()

    def _selected_profile_name(self) -> str | None:
        item = self.list_profiles.currentItem()
        return item.text() if item else None

    def _on_profile_add(self):
        nombre, ok = QInputDialog.getText(self, "Nuevo perfil", "Nombre del perfil:")
        if not ok:
            return
        nombre = str(nombre).strip()
        if not nombre:
            return
        perfiles = listar_db_profiles()
        if nombre in perfiles:
            QMessageBox.warning(self, "Aviso", "Ya existe un perfil con ese nombre.")
            return
        guardar_db_profile(
            nombre,
            self.get_config().to_psycopg2_kwargs(),
            include_password=self.chk_save_password.isChecked(),
        )
        self._refresh_profiles()

    def _on_profile_rename(self):
        nombre = self._selected_profile_name()
        if not nombre:
            QMessageBox.warning(self, "Aviso", "Selecciona un perfil.")
            return
        nuevo, ok = QInputDialog.getText(self, "Renombrar perfil", "Nuevo nombre:", text=nombre)
        if not ok:
            return
        nuevo = str(nuevo).strip()
        if not nuevo or nuevo == nombre:
            return
        perfiles = listar_db_profiles()
        if nuevo in perfiles:
            QMessageBox.warning(self, "Aviso", "Ya existe un perfil con ese nombre.")
            return
        data = cargar_config_json()
        profiles = data.get("database_profiles", {})
        if not isinstance(profiles, dict) or nombre not in profiles:
            return

        profiles[nuevo] = profiles.pop(nombre)
        data["database_profiles"] = profiles

        if data.get("database_active_profile") == nombre:
            data["database_active_profile"] = nuevo
            if isinstance(profiles.get(nuevo), dict):
                data["database"] = dict(profiles[nuevo])

        guardar_config_json(data)
        self._refresh_profiles()
        self._set_status_line()

    def _on_profile_delete(self):
        nombre = self._selected_profile_name()
        if not nombre:
            QMessageBox.warning(self, "Aviso", "Selecciona un perfil.")
            return
        borrar_db_profile(nombre)
        self._refresh_profiles()
        self._set_status_line()

    def _on_profile_load(self):
        nombre = self._selected_profile_name()
        if not nombre:
            QMessageBox.warning(self, "Aviso", "Selecciona un perfil.")
            return
        perfiles = listar_db_profiles()
        cfg = perfiles.get(nombre, {})
        if not isinstance(cfg, dict):
            return
        self.txt_host.setText(str(cfg.get("host", "")))
        self.spin_port.setValue(int(cfg.get("port", 5432)))
        self.txt_user.setText(str(cfg.get("user", "")))
        self.txt_password.setText(str(cfg.get("password", "")))
        self.txt_dbname.setText(str(cfg.get("dbname", "")))
        self.tabs.setCurrentWidget(self._tab_connection)

    def _on_profile_save_from_fields(self):
        nombre = self._selected_profile_name()
        if not nombre:
            nombre, ok = QInputDialog.getText(self, "Guardar perfil", "Nombre del perfil:")
            if not ok:
                return
            nombre = str(nombre).strip()
            if not nombre:
                return
        cfg = self.get_config().to_psycopg2_kwargs()
        guardar_db_profile(nombre, cfg, include_password=self.chk_save_password.isChecked())
        self._refresh_profiles()

    def _on_profile_activate(self):
        nombre = self._selected_profile_name()
        if not nombre:
            QMessageBox.warning(self, "Aviso", "Selecciona un perfil.")
            return
        perfiles = listar_db_profiles()
        cfg = perfiles.get(nombre, {})
        if not isinstance(cfg, dict):
            return

        if not cfg.get("password"):
            pwd, ok = QInputDialog.getText(
                self,
                "Password requerido",
                f"Introduce el password para el perfil '{nombre}':",
                QLineEdit.Password,
            )
            if not ok:
                return
            cfg = dict(cfg)
            cfg["password"] = str(pwd)

        try:
            conn = conectar_bd_config(cfg)
            conn.close()
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo conectar con el perfil:\n{exc}")
            return

        try:
            set_db_active_profile(nombre)
        except Exception:
            pass

        # Mantener 'database' sincronizado con el perfil activo (sin password si no se quiere persistir).
        cfg_to_save = dict(cfg)
        if not self.chk_save_password.isChecked():
            cfg_to_save.pop("password", None)
        try:
            guardar_db_config(cfg_to_save)
        except Exception:
            pass

        self.txt_host.setText(str(cfg.get("host", "")))
        self.spin_port.setValue(int(cfg.get("port", 5432)))
        self.txt_user.setText(str(cfg.get("user", "")))
        self.txt_password.setText(str(cfg.get("password", "")))
        self.txt_dbname.setText(str(cfg.get("dbname", "")))

        self.connection_applied.emit(self.get_config())
        QMessageBox.information(self, "OK", f"Perfil activado: {nombre}")
        self._refresh_profiles()
        self._set_status_line()


class DbSchemaDialog(QDialog):
    def __init__(self, conn, sql_target: QTextEdit | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Esquema de Base de Datos (tablas y atributos)")
        self.setModal(False)
        self.setWindowModality(Qt.NonModal)
        self.resize(800, 520)

        self.conn = conn
        self.schema = "public"
        self.sql_target = sql_target

        root = QVBoxLayout(self)

        top = QHBoxLayout()
        self.cmb_schema = QComboBox()
        self.cmb_schema.setEditable(False)
        self.cmb_schema.currentTextChanged.connect(self._on_schema_changed)
        self.txt_filter = QLineEdit()
        self.txt_filter.setPlaceholderText("Filtrar tablas...")
        self.txt_filter.textChanged.connect(self._apply_filter)
        self.btn_refresh = QPushButton("Actualizar")
        self.btn_refresh.clicked.connect(self.refresh)
        top.addWidget(QLabel("Schema"))
        top.addWidget(self.cmb_schema)
        top.addWidget(self.txt_filter, 1)
        top.addWidget(self.btn_refresh)
        root.addLayout(top)

        body = QHBoxLayout()

        left = QVBoxLayout()
        left.addWidget(QLabel("Tablas"))
        self.list_tables = QListWidget()
        self.list_tables.currentTextChanged.connect(self._on_table_selected)
        left.addWidget(self.list_tables, 1)
        body.addLayout(left, 1)

        right = QVBoxLayout()
        right.addWidget(QLabel("Atributos"))
        self.table_cols = QTableWidget(0, 5)
        self.table_cols.setHorizontalHeaderLabels(["Columna", "Tipo", "NULL", "PK", "FK"])
        self.table_cols.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_cols.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_cols.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_cols.horizontalHeader().setStretchLastSection(True)
        right.addWidget(self.table_cols, 1)
        helper = QHBoxLayout()
        self.btn_copy_table = QPushButton("Copiar tabla")
        self.btn_copy_col = QPushButton("Copiar columna")
        self.btn_insert_table = QPushButton("Insertar tabla en SQL")
        self.btn_insert_col = QPushButton("Insertar columna en SQL")
        self.btn_template_select = QPushButton("SELECT LIMIT 100")
        self.btn_template_where = QPushButton("SELECT con WHERE")
        self.btn_template_join = QPushButton("JOIN (usar FK seleccionada)")
        helper.addWidget(self.btn_copy_table)
        helper.addWidget(self.btn_copy_col)
        helper.addWidget(self.btn_insert_table)
        helper.addWidget(self.btn_insert_col)
        helper.addWidget(self.btn_template_select)
        helper.addWidget(self.btn_template_where)
        helper.addWidget(self.btn_template_join)
        right.addLayout(helper)
        body.addLayout(right, 2)

        root.addLayout(body, 1)

        close_box = QDialogButtonBox(QDialogButtonBox.Close)
        close_box.rejected.connect(self.reject)
        close_box.accepted.connect(self.accept)
        root.addWidget(close_box)

        self.refresh()

        self.btn_copy_table.clicked.connect(self._copy_table)
        self.btn_copy_col.clicked.connect(self._copy_column)
        self.btn_insert_table.clicked.connect(lambda: self._insert_text(self._current_table_name()))
        self.btn_insert_col.clicked.connect(lambda: self._insert_text(self._current_column_name()))
        self.btn_template_select.clicked.connect(self._insert_select_template)
        self.btn_template_where.clicked.connect(self._insert_where_template)
        self.btn_template_join.clicked.connect(self._insert_join_template)

    def refresh(self):
        try:
            schemas = listar_schemas(self.conn)
            if not schemas:
                schemas = ["public"]
            self.cmb_schema.blockSignals(True)
            self.cmb_schema.clear()
            self.cmb_schema.addItems(schemas)
            if self.schema in schemas:
                self.cmb_schema.setCurrentText(self.schema)
            else:
                self.schema = schemas[0]
                self.cmb_schema.setCurrentText(self.schema)
            self.cmb_schema.blockSignals(False)

            tablas = listar_tablas(self.conn, schema=self.schema)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudo leer el esquema: {exc}")
            return

        self.list_tables.blockSignals(True)
        self.list_tables.clear()
        for t in tablas:
            self.list_tables.addItem(t)
        self.list_tables.blockSignals(False)

        self._apply_filter()

        if tablas:
            self.list_tables.setCurrentRow(0)
        else:
            self._set_columns([])

    def _set_columns(self, columns):
        self.table_cols.setRowCount(0)
        for col in columns:
            row = self.table_cols.rowCount()
            self.table_cols.insertRow(row)
            self.table_cols.setItem(row, 0, QTableWidgetItem(col.name))
            self.table_cols.setItem(row, 1, QTableWidgetItem(col.data_type))
            self.table_cols.setItem(row, 2, QTableWidgetItem("Sí" if col.is_nullable else "No"))
            self.table_cols.setItem(row, 3, QTableWidgetItem("Sí" if col.is_pk else ""))
            self.table_cols.setItem(row, 4, QTableWidgetItem(col.fk_ref or ""))
        self.table_cols.resizeColumnsToContents()

    def _on_table_selected(self, table: str):
        if not table:
            self._set_columns([])
            return
        try:
            columns = listar_columnas(self.conn, table=table, schema=self.schema)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"No se pudieron leer columnas: {exc}")
            self._set_columns([])
            return
        self._set_columns(columns)

    def _on_schema_changed(self, schema: str):
        if not schema:
            return
        self.schema = schema
        self.refresh()

    def _apply_filter(self):
        term = self.txt_filter.text().strip().lower()
        for i in range(self.list_tables.count()):
            item = self.list_tables.item(i)
            if item is None:
                continue
            item.setHidden(bool(term) and term not in item.text().lower())

    def _current_table_name(self) -> str:
        item = self.list_tables.currentItem()
        return item.text() if item else ""

    def _current_column_name(self) -> str:
        row = self.table_cols.currentRow()
        if row < 0:
            return ""
        item = self.table_cols.item(row, 0)
        return item.text() if item else ""

    def _insert_text(self, text: str):
        if not text:
            return
        if self.sql_target is None:
            QApplication.clipboard().setText(text)
            QMessageBox.information(self, "Copiado", "No se encontró editor SQL. Se copió al portapapeles.")
            return
        cursor = self.sql_target.textCursor()
        cursor.insertText(text)
        self.sql_target.setTextCursor(cursor)
        self.sql_target.setFocus()

    def _copy_table(self):
        name = self._current_table_name()
        if not name:
            return
        QApplication.clipboard().setText(name)

    def _copy_column(self):
        name = self._current_column_name()
        if not name:
            return
        QApplication.clipboard().setText(name)

    def _insert_select_template(self):
        table = self._current_table_name()
        if not table:
            return
        sql = f"SELECT * FROM {self.schema}.{table} LIMIT 100;"
        self._insert_text(sql)

    def _insert_where_template(self):
        table = self._current_table_name()
        col = self._current_column_name()
        if not table:
            return
        where = f" WHERE {col} = %s" if col else " WHERE ..."
        sql = f"SELECT * FROM {self.schema}.{table}{where} LIMIT 100;"
        self._insert_text(sql)

    def _insert_join_template(self):
        table = self._current_table_name()
        row = self.table_cols.currentRow()
        if not table or row < 0:
            return
        fk_item = self.table_cols.item(row, 4)
        col_item = self.table_cols.item(row, 0)
        fk_ref = fk_item.text().strip() if fk_item else ""
        col = col_item.text().strip() if col_item else ""
        if not fk_ref or not col:
            QMessageBox.information(self, "JOIN", "Selecciona una columna que tenga FK.")
            return

        # fk_ref esperado: schema.table(column)
        ref_schema = self.schema
        ref_table = ""
        ref_col = ""
        try:
            left, inside = fk_ref.split("(", 1)
            inside = inside.rstrip(")")
            if "." in left:
                ref_schema, ref_table = left.split(".", 1)
            else:
                ref_table = left
            ref_col = inside
        except Exception:
            QMessageBox.information(self, "JOIN", "Formato FK no reconocido.")
            return

        sql = (
            f"SELECT *\n"
            f"FROM {self.schema}.{table} t\n"
            f"JOIN {ref_schema}.{ref_table} r ON t.{col} = r.{ref_col}\n"
            f"LIMIT 100;"
        )
        self._insert_text(sql)
