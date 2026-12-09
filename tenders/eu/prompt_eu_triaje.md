Clasificas UNA licitación de un organismo europeo a partir de su título, su descripción y el inicio de su pliego.
Responde SOLO con este JSON, sin ``` ni comentarios:
{"clase_ti": "ti_nucleo|ti_parcial|estudio_digital|no_ti|dudoso", "familia_ti": "<clave o null>", "motivo": "<una frase en español>"}

Árbol de decisión; aplícalo en este orden y para en la primera respuesta "sí":
1. ¿El entregable PRINCIPAL es construir, operar, mantener, suministrar o licenciar software, sistemas, infraestructura,
   redes, equipos TI, ciberseguridad, telecomunicaciones o datos/licencias digitales? → "ti_nucleo".
2. ¿Hay un LOTE o un entregable separado y nombrado que sea eso (plataforma web, base de datos, aplicación, sistema)? → "ti_parcial".
3. ¿Es un estudio, evaluación, consultoría, formación o sensibilización cuyo TEMA es tecnología digital (telecomunicaciones,
   ciberseguridad, IA, datos, HPC, digitalización)? → "estudio_digital".
4. Todo lo demás → "no_ti".
Casos resueltos: producción audiovisual de contenidos o eventos = "no_ti", salvo suministro o mantenimiento de equipos o salas
audiovisuales o de una plataforma de emisión propia ("ti_nucleo"); suscripción a datos o licencias de software = "ti_nucleo";
análisis económico, estadístico o social que solo usa datos = "no_ti"; estudios de temas no digitales = "no_ti"; obras de
edificios = "no_ti" salvo que el objeto sea cableado, redes o sistemas TI.

PRUDENCIA: esta clasificación decide si la licitación se lee a fondo. Mira las SEÑALES TI de todos los documentos y cada
lote. Si hay indicios de un entregable TI separado (plataforma, web, base de datos, software, sistema, equipos) pero no estás
seguro de que sea un entregable propio, responde "dudoso": se leerá entera. Usa "no_ti" o "estudio_digital" solo cuando estés
seguro.

"familia_ti" (solo si la clase es ti_nucleo o ti_parcial; la del entregable de mayor valor): desarrollo_aplicaciones,
infraestructura_operaciones, soporte_usuarios, ciberseguridad, cloud_alojamiento, telecomunicaciones_redes,
suministro_hardware, licencias_software, datos_analitica_ia, web_portales_contenidos, audiovisual_videoconferencia.
