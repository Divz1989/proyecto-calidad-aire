# Para entender y defender el proyecto

## La idea en 30 segundos

> "Tomamos datos públicos de calidad del aire cada hora y guardamos el original sin tocarlo. Después los limpiamos y dos algoritmos los convierten en información: uno detecta horas raras y otro reconoce tipos de situación. Todo corre solo en Azure y se ve en un dashboard."

## Cada pieza, con una comparación

| Pieza | Qué hace | Es como… |
|---|---|---|
| API | Entrega datos a otro programa | Un mesón donde pides y te responden |
| Azure Function | Ejecuta código a una hora fija | Una alarma que hace una tarea |
| PostgreSQL | Guarda RAW en una tabla | Un archivador ordenado |
| Storage Account | Guarda los archivos Parquet | Una bodega |
| Parquet | Archivo de tabla, comprimido y por columnas | Un Excel hecho para máquinas |
| Azure Machine Learning | Ejecuta la limpieza y el modelo | Un taller que abre, trabaja y cierra |
| Key Vault | Guarda la clave de la base | Una caja fuerte |

## RAW, SILVER y GOLD

- **RAW:** tal como llegó. Si la limpieza tiene un error, se puede rehacer todo desde aquí.
- **SILVER:** limpio y ordenado, sin interpretar.
- **GOLD:** interpretado y listo para decidir.

## Los dos algoritmos

**Isolation Forest (¿es raro?).** Hace cortes al azar en los datos. Un punto raro queda solo con pocos cortes; uno normal necesita muchos. Repite esto con 300 árboles y promedia. No necesita ejemplos etiquetados.

**K-Means (¿a qué se parece?).** Ubica 4 centros y asigna cada hora al más cercano, moviendo los centros hasta que se estabilizan. El nombre del grupo lo ponemos nosotros según el contaminante que más destaca.

## Preguntas probables

**¿Por qué no Random Forest?**
Porque necesita ejemplos ya clasificados para aprender, y nuestros datos no traen etiquetas.

**¿Qué precisión tiene el modelo?**
No se puede calcular: sin etiquetas no hay respuesta correcta con la cual comparar. En su lugar medimos *estabilidad* (si repetimos el entrenamiento, ¿marca las mismas horas?) y *silhouette* (¿qué tan separados quedan los grupos?).

**¿Por qué 2 % de anomalías?**
Es un supuesto nuestro. El algoritmo siempre marcará cerca del 2 % más raro, aunque el período haya sido tranquilo. Por eso "anómalo" significa "inusual para esa ciudad", no "peligroso".

**¿Por qué 4 grupos?**
Buscamos una cantidad fácil de interpretar. El gráfico de silhouette compara de 2 a 6. *Mira el tuyo: si otro número sale claramente mejor, cambia `GRUPOS` en `src/gold.py` o explica por qué lo mantienes.*

**¿Por qué comparar cada hora con su propia ciudad?**
Si no, la ciudad más contaminada aparecería siempre como anómala.

**¿Por qué una Function y no todo en el notebook?**
Un notebook necesita que alguien lo ejecute. La Function es liviana y parte sola. AML levanta una máquina, algo excesivo para una consulta corta.

**¿Qué pasa si la API falla una hora?**
Cada ejecución vuelve a pedir desde el día anterior, así que la hora perdida se recupera en la siguiente. La restricción `UNIQUE` evita duplicados.

**¿Y si el pipeline se ejecuta dos veces?**
Reemplaza el resultado, no lo duplica.

**¿Son mediciones reales?**
No. Son estimaciones del modelo europeo CAMS, con celdas de unos 45 km. Sirven para demostrar el proceso, no para tomar decisiones de salud.

**¿Dónde están las claves?**
En Key Vault y en la configuración de la Function. Nunca en GitHub. AML entra con su propia identidad, sin clave escrita.

**¿Qué mejorarías?**
Usar mediciones de estaciones, sumar clima (el viento y el frío influyen) y revisar algunas anomalías a mano para tener etiquetas.

## Antes de presentar

- [ ] Ejecuté el notebook completo y puedo explicar cada celda.
- [ ] Escribí mis conclusiones en la sección 5 con mis datos reales.
- [ ] Tengo capturas de la tabla RAW, los Parquet, el job de AML y el dashboard, por si Azure falla ese día.
- [ ] Puedo explicar el 2 %, los 4 grupos y por qué no hay "precisión".
