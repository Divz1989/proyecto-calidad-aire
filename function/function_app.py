"""Azure Function: se ejecuta sola en el minuto 5 de cada hora."""
import logging

import azure.functions as func

import ingesta

app = func.FunctionApp()


# Formato: segundo minuto hora día mes día-de-semana
@app.timer_trigger(schedule="0 5 * * * *", arg_name="timer", run_on_startup=False)
def ingesta_horaria(timer: func.TimerRequest) -> None:
    leidas, nuevas = ingesta.ejecutar(dias_atras=1)
    logging.info("Ingesta lista. Horas leídas: %s, filas nuevas: %s", leidas, nuevas)
