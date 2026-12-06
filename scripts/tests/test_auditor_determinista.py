"""Pruebas de scripts/auditor_determinista.py con repositorios falsos (tmp_path)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import auditor_determinista as aud


SECURITY_CONFIG = aud.BACKEND_JAVA / "com/software/TPE/config/SecurityConfig.java"


def _escribir(raiz, relativa, contenido):
    ruta = raiz / relativa
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


def _repo_base(raiz):
    """Repositorio mínimo que cumple las cuatro verificaciones."""
    _escribir(
        raiz,
        SECURITY_CONFIG,
        "http.authorizeHttpRequests(auth -> auth\n"
        "    .anyRequest().authenticated()\n"
        ");\n",
    )
    _escribir(
        raiz,
        aud.USER_JAVA,
        "@Data\n"
        "public class User {\n"
        "    @ToString.Exclude\n"
        "    private String password;\n"
        "}\n",
    )
    _escribir(raiz, aud.CONFIG_API_JS, "const URL = 'http://localhost:8080';\n")
    _escribir(raiz, "frontend/src/App.js", "const x = process.env.REACT_APP_API_URL;\n")
    _escribir(raiz, "README.md", "APP_JWT_SECRET debe definirse en el entorno.\n")
    return raiz


def test_ad01_cumple_con_anyrequest_authenticated(tmp_path):
    _repo_base(tmp_path)
    cumple, evidencia, _ = aud.verificar_sin_permit_all(tmp_path)
    assert cumple is True
    assert evidencia == []


def test_ad01_detecta_anyrequest_permitall(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, SECURITY_CONFIG, "http.authorizeHttpRequests(auth -> auth\n    .anyRequest().permitAll()\n);\n")
    cumple, evidencia, _ = aud.verificar_sin_permit_all(tmp_path)
    assert cumple is False
    assert evidencia == [f"{SECURITY_CONFIG.as_posix()}:2"]


def test_ad01_detecta_permitall_en_varias_lineas(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, SECURITY_CONFIG, "auth\n    .anyRequest()\n    .permitAll()\n")
    cumple, evidencia, _ = aud.verificar_sin_permit_all(tmp_path)
    assert cumple is False
    assert evidencia == [f"{SECURITY_CONFIG.as_posix()}:2"]


def test_ad02_cumple_si_password_tiene_tostring_exclude(tmp_path):
    _repo_base(tmp_path)
    cumple, evidencia, nota = aud.verificar_password_fuera_de_tostring(tmp_path)
    assert cumple is True
    assert nota == ""


def test_ad02_no_cumple_si_password_no_esta_excluido(tmp_path):
    _repo_base(tmp_path)
    _escribir(
        tmp_path,
        aud.USER_JAVA,
        "@Data\npublic class User {\n    private String password;\n}\n",
    )
    cumple, _, _ = aud.verificar_password_fuera_de_tostring(tmp_path)
    assert cumple is False


def test_ad02_toString_explicito_se_marca_para_revision(tmp_path):
    _repo_base(tmp_path)
    _escribir(
        tmp_path,
        aud.USER_JAVA,
        "public class User {\n    private String password;\n"
        "    public String toString() { return \"User\"; }\n}\n",
    )
    cumple, _, nota = aud.verificar_password_fuera_de_tostring(tmp_path)
    assert cumple is False
    assert "revisar a mano" in nota


def test_ad03_cumple_si_solo_config_tiene_localhost(tmp_path):
    _repo_base(tmp_path)
    cumple, evidencia, _ = aud.verificar_url_base_configurable(tmp_path)
    assert cumple is True
    assert evidencia == []


def test_ad03_no_cumple_con_localhost_fuera_de_config(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, "frontend/src/Components/NewsFeed.js", "fetch('http://localhost:8080/api/posts');\n")
    cumple, evidencia, _ = aud.verificar_url_base_configurable(tmp_path)
    assert cumple is False
    assert evidencia == ["frontend/src/Components/NewsFeed.js:1"]


def test_ad03_ignora_archivos_de_prueba(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, "frontend/src/Components/NewsFeed.test.js", "const u = 'http://localhost:8080';\n")
    cumple, _, _ = aud.verificar_url_base_configurable(tmp_path)
    assert cumple is True


def test_ad04_cumple_sin_valores_reales(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, "TPE/src/main/resources/application.properties", "# APP_JWT_SECRET=\n")
    cumple, evidencia, _ = aud.verificar_sin_secreto_commiteado(tmp_path)
    assert cumple is True
    assert evidencia == []


def test_ad04_detecta_secreto_commiteado(tmp_path):
    _repo_base(tmp_path)
    valor = "k" * 3 + "Xq9" + "vBz7LmP2wRt8NcY4hJ6sD0fG1aE5uI"  # valor de prueba, construido en partes
    _escribir(
        tmp_path,
        "TPE/src/main/resources/application.properties",
        "APP_JWT_SECRET=" + valor + "\n",
    )
    cumple, evidencia, _ = aud.verificar_sin_secreto_commiteado(tmp_path)
    assert cumple is False
    assert evidencia == ["TPE/src/main/resources/application.properties:1"]


def test_carpeta_faltante_no_cumple_con_nota(tmp_path):
    cumple, evidencia, nota = aud.verificar_sin_permit_all(tmp_path)
    assert cumple is False
    assert evidencia == []
    assert "No existe" in nota


def test_auditar_devuelve_las_cuatro_verificaciones(tmp_path):
    _repo_base(tmp_path)
    resultados = aud.auditar(tmp_path)
    assert [r["id"] for r in resultados] == ["AD-01", "AD-02", "AD-03", "AD-04"]
    for r in resultados:
        assert set(r) == {"id", "descripcion", "cumple", "evidencia", "nota"}


def test_main_estricto_devuelve_1_si_algo_falla(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, "frontend/src/App.js", "fetch('http://localhost:8080');\n")
    assert aud.main(["--estricto"], raiz=tmp_path) == 1


def test_main_sin_estricto_devuelve_0_aunque_falle(tmp_path):
    _repo_base(tmp_path)
    _escribir(tmp_path, "frontend/src/App.js", "fetch('http://localhost:8080');\n")
    assert aud.main([], raiz=tmp_path) == 0


def test_main_escribe_salida_json(tmp_path):
    _repo_base(tmp_path)
    destino = tmp_path / "salida" / "resultado.json"
    assert aud.main(["--salida", str(destino)], raiz=tmp_path) == 0
    datos = json.loads(destino.read_text(encoding="utf-8"))
    assert [d["id"] for d in datos] == ["AD-01", "AD-02", "AD-03", "AD-04"]


def test_main_rechaza_argumento_desconocido(tmp_path):
    assert aud.main(["--raro"], raiz=tmp_path) == 2


def test_ad04_ignora_valores_de_ejemplo(tmp_path):
    _repo_base(tmp_path)
    _escribir(
        tmp_path,
        "CLAUDE.md",
        'export APP_JWT_SECRET="una-cadena-de-prueba-de-al-menos-32-caracteres"\n',
    )
    cumple, evidencia, _ = aud.verificar_sin_secreto_commiteado(tmp_path)
    assert cumple is True
    assert evidencia == []
