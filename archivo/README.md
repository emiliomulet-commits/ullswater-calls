# Archivo de ayudas cerradas

Nada de lo que cierra se pierde. Cada día se guarda en la base D1 **privada** `ullswater-archivo` (jurisdicción UE):

| Tabla | Qué guarda | Fuente |
|---|---|---|
| `ayuda` | Toda convocatoria UE 2021-2027 cerrada y todo lo que publicamos, con nuestra ficha | Portal F&T, BDNS |
| `evaluacion` | Propuestas presentadas, admitidas, financiadas, en reserva e importes, con el aviso original | Portal F&T |
| `concesion` | Entidad, importe y fecha de cada ayuda concedida en España | BDNS |
| `concesion_total` | Totales por convocatoria | BDNS |

- `evaluacion.ambito`: `topic` son cifras del topic; `convocatoria` es el total de la call y **no se suma entre topics**; `texto`, sin cifras fiables.
- **Personas físicas:** no se guardan ni nombre ni NIF, solo el número y la suma. Tampoco sociedades civiles ni comunidades de bienes.
- La BDNS retira las concesiones a los cuatro años. Aquí se conservan las de entidades.
- El repositorio es público: los datos no se suben al repositorio ni como artefacto.
