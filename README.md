# La Jugada · piloto automático

Aquí vive el piloto de la app **La Jugada**. Todos los días, en los servidores de GitHub (sin el móvil ni el ordenador):

1. Baja los resultados oficiales de Bonoloto, Primitiva, Euromillones y El Gordo, y las cuotas y resultados de unas 20 ligas de fútbol (football-data.co.uk).
2. Comprueba las apuestas ficticias que estaban pendientes.
3. Hace las apuestas ficticias del próximo sorteo y de los próximos partidos.
4. Aprende: corrige las probabilidades con miles de partidos, retira las estrategias que pierden y prueba variantes nuevas.
5. Manda un resumen diario al móvil (si está puesto ntfy).

Todo es **dinero ficticio**. No compra nada de verdad.

- `piloto.py` y `futbol.py`: el programa.
- `.github/workflows/piloto.yml`: cuándo se ejecuta (cada noche y cada mañana).
- `data/`: lo que lee la app (se rellena solo).
- `index.html`: la app, para instalarla en el móvil desde GitHub Pages.
