import argparse
import json
import os
from datetime import datetime

def update_mood_history(force=False, from_date=None, to_date=None):
    news_file = 'data/news.json'
    mood_file = 'data/mood_history.json'
    
    if not os.path.exists(news_file):
        print("No se encontró news.json")
        return

    with open(news_file, 'r', encoding='utf-8') as f:
        news = json.load(f)

    # 1. Agrupar sentimientos por fecha (YYYY-MM-DD) y sección
    # Secciones válidas: economia, sociedad, deportes, cultura. 'alava' es el global del día.
    valid_sections = ['economia', 'sociedad', 'deportes', 'cultura']
    daily_scores = {sec: {} for sec in ['alava'] + valid_sections}
    
    for item in news:
        if item.get('is_summary'):
            continue
            
        date_str = item.get('date', '')
        if not date_str or len(date_str) < 10:
            continue
            
        day = date_str[:10]
        
        try:
            score = float(item.get('sentiment', 0))
        except (ValueError, TypeError):
            continue

        # Determinamos la sección: si no es una sección específica, pertenece exclusivamente a 'alava'
        section = item.get('source_section')
        if section not in valid_sections:
            section = 'alava'

        if day not in daily_scores[section]:
            daily_scores[section][day] = []
        daily_scores[section][day].append(score)

    # 2. Cargar historial existente y migrar si es necesario
    history_dict = {sec: {} for sec in ['alava'] + valid_sections}
    if os.path.exists(mood_file):
        try:
            with open(mood_file, 'r', encoding='utf-8') as f:
                old_data = json.load(f)
                
                # Caso A: El archivo antiguo era una lista plana (solo para 'alava')
                if isinstance(old_data, list):
                    print("    [MIGRACIÓN] Convirtiendo historial de Mood plano al nuevo formato estructurado por secciones...")
                    for entry in old_data:
                        history_dict['alava'][entry['date']] = entry['score']
                # Caso B: El archivo ya tiene el nuevo formato de diccionario
                elif isinstance(old_data, dict):
                    for sec in history_dict.keys():
                        if sec in old_data:
                            for entry in old_data[sec]:
                                history_dict[sec][entry['date']] = entry['score']
        except Exception as e:
            print(f"    [AVISO] No se pudo cargar el historial anterior de Mood: {e}")

    # 3. Fusionar las puntuaciones respetando la inmutabilidad de días pasados
    today_str = datetime.now().strftime('%Y-%m-%d')

    for sec in history_dict.keys():
        for day, scores in daily_scores[sec].items():
            if not scores:
                continue

            # Si el día es pasado y ya se guardó con una puntuación real (!= 0.0), mantenemos su valor persistido
            if not force and day < today_str and day in history_dict[sec] and history_dict[sec][day] != 0.0:
                continue

            # Limitamos la recalculación forzada al rango solicitado
            if force and from_date and day < from_date:
                continue
            if force and to_date and day > to_date:
                continue

            # Calculamos o actualizamos la nota media para el día de hoy, días no registrados o días con 0.0 previo
            avg_score = sum(scores) / len(scores)
            history_dict[sec][day] = round(avg_score, 2)

    # 4. Convertir a listas ordenadas cronológicamente
    final_history = {}
    for sec in history_dict.keys():
        sec_list = []
        for day in sorted(history_dict[sec].keys()):
            sec_list.append({
                "date": day,
                "score": history_dict[sec][day]
            })
        final_history[sec] = sec_list

    with open(mood_file, 'w', encoding='utf-8') as f:
        json.dump(final_history, f, indent=2, ensure_ascii=False)
    
    print(f"Historial de 'Mood' por secciones actualizado correctamente en {mood_file}.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true', help='Recalcula también días pasados')
    parser.add_argument('--from', dest='from_date', default=None)
    parser.add_argument('--to', dest='to_date', default=None)
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    update_mood_history(force=args.force, from_date=args.from_date, to_date=args.to_date)
