import re
from datetime import datetime, timedelta
from typing import Tuple, Optional
from zoneinfo import ZoneInfo

class TimeParser:
    @staticmethod
    def parse(text: str) -> Tuple[Optional[str], Optional[datetime]]:
        fuso = ZoneInfo("America/Sao_Paulo")
        
        # "daqui X horas/minutos"
        relative_match = re.search(r"daqui\s+(\d+)\s+(horas?|minutos?)", text, re.IGNORECASE)
        if relative_match:
            number = int(relative_match.group(1))
            unit = relative_match.group(2).lower()
            delta = timedelta(hours=number) if "hora" in unit else timedelta(minutes=number)
            now = datetime.now(fuso)
            target_time = now + delta
            description = re.sub(r"daqui\s+\d+\s+(horas?|minutos?)", "", text, flags=re.IGNORECASE).strip()
            return description, target_time

        # "amanhã às HH:MM"
        tomorrow_match = re.search(r"amanhã\s+às\s+(\d{1,2})[h:](\d{2})?", text, re.IGNORECASE)
        if tomorrow_match:
            hour = int(tomorrow_match.group(1))
            minute = int(tomorrow_match.group(2)) if tomorrow_match.group(2) else 0
            target_time = datetime.now(fuso).replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=1)
            description = re.sub(r"amanhã\s+às\s+\d{1,2}[h:]?\d{0,2}", "", text, flags=re.IGNORECASE).strip()
            return description, target_time

        # "às HH:MM" ou "às HHh"
        time_match = re.search(r"às\s+(\d{1,2})[h:](\d{2})?", text, re.IGNORECASE)
        if time_match:
            hour = int(time_match.group(1))
            minute = int(time_match.group(2)) if time_match.group(2) else 0
            target_time = datetime.now(fuso).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target_time < datetime.now(fuso):
                target_time += timedelta(days=1)
            description = re.sub(r"às\s+\d{1,2}[h:]?\d{0,2}", "", text, flags=re.IGNORECASE).strip()
            return description, target_time

        return None, None