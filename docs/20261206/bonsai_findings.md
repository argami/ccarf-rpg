# CCAR-F POC: Análisis de estado y prioridades de mejora
## Reporitorio: ~/Documents/wizeline/certificate/anthropic/ccarf-rpg
**Fecha**: 2026-12-06 | **Autor**: Argami

---

## Resumen

`ccarf-rpg` es un POC de Three.js (2D game) para estudiar CCAR-F. Tiene builds Python, demos, creatures, etc. Actualmente:

- **Estructura**: `main` = código, `gh-pages` = site publicado
- **Workflow**: `build_arena.py` construye HTML con patches, `probe.py` para tests
- **Estado**: POC funcional pero con brechas de buenas prácticas de producción

---

## 🔴 Prioridad Crítica (bloqueantes)

### 1. Tests y CI/CD (IMEDIATO)
**Evidencia**: No hay `pytest`, no hay `.github/workflows/` visible en la estructura base. El build depende de patches.

**Impacto**: Un commit malformatorio romperá el build sin detección.

**Acción**: 
- Crear `tests/` con coverage >80%
- Pipeline: build → lint → test → publish
- Validar que patches no se rompan

### 2. Build reproducible
**Evidencia**: Los nombres de modelos GLB son hashes (`x59pqJscry`, `Z9lddNpM1M`). Cada build es único, difícil de depurar.

**Impacto**: No reproducibles, difícil de comparar builds, problema de caché de CDN.

**Acción**: 
- Usar URLs predefinidas en `assets/` o hashes deterministas (SHA256 del contenido)

### 3. Validación de i18n
**Evidencia**: `i18n.json` tiene strings en español como keys, pero no hay validación que evite errores de mapeo español→inglés.

**Impacto**: Puntos de fallo silencioso en runtime.

**Acción**: Validar que todos los keys existan en ambos idiomas.

---

## 🟡 Prioridad Media (primeras horas/días)

### 4. Observabilidad
**Evidencia**: `probe.py` tiene un `probe-id` pero sin logging de estado del juego en tiempo real.

**Impacto**: No sabes si una zona está renderizada o no.

**Acción**: 
- Logging en consola durante build
- Métricas básicas: zonas renderizadas, errores, tiempos de carga

### 5. Documentación del build
**Evidencia**: El README tiene los pasos pero no explica por qué fallan los patches.

**Impacto**: Difícil para otros contribuir.

**Acción**: 
- Añadir sección "Diagnóstico" en README
- Añadir README de cada patch

### 6. Validación del mapo de datos
**Evidencia**: El JSON del mapa está hard-coded y no se valida que tenga las zonas correctas.

**Impacto**: Datos inconsistentes con el diseño.

**Acción**: Validar automáticamente antes del build.

---

## 🟢 Prioridad Baja (luego)

### 7. Modelos GLB
**Evidencia**: 20 modelos + overhead, sin validación.

**Impacto**: Pequeño overhead, pero no crítico.

**Acción**: Validar que los asset URLs existan.

### 8. Landing page
**Evidencia**: HTML estático, no se valida que los links funcionen.

**Impacto**: Experiencia de usuario básica.

**Acción**: Validar enlaces durante deploy.

### 9. Assets
**Evidencia**: La carpeta `assets/` está marcada "dev only" pero tiene referencias que no están en `demo/`.

**Impacto**: Desync potencial en CI.

**Acción**: Actualizar listados de assets usables.

---

## Notas

- **Estándares**: Clean code, testing, CI/CD, observabilidad, seguridad
- **Tecnologías**: Python, Three.js, Playwright, GitHub Actions
- **Contexto**: CCAR-F exam prep, independent de flashcards
