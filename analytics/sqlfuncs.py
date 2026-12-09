"""Zaman gruplamaları (ay, haftanın günü, saat) için veritabanı ifadeleri.

Django'nun TruncMonth / Extract* fonksiyonları SQLite'ta saat dilimi dönüşümünü her satır
için Python'a geri çağrı (django_datetime_trunc ...) yaparak hesaplar. 100.000 kayıtta bu
tek başına yüzlerce milisaniye sürer (bkz. docs/05 P44). Uygulamanın saat dilimi ölçülen
dönem boyunca sabit bir UTC farkına sahipse (Europe/Istanbul 2016'dan beri UTC+3, yaz
saati yok) SQLite'ın yerleşik datetime/strftime fonksiyonları kullanılır. Diğer durumlarda
(PostgreSQL veya yaz saati uygulanan dilim) Django'nun standart ifadelerine dönülür.
"""
from datetime import timedelta

from django.db import connection
from django.db.models import CharField, F, Func, IntegerField, Value
from django.db.models.functions import Cast, ExtractHour, ExtractIsoWeekDay, Substr, TruncMonth
from django.utils import timezone


def fixed_offset_minutes(start, end):
    """Dönem boyunca sabitse yerel saat diliminin UTC farkı (dakika), değilse None."""
    tz = timezone.get_current_timezone()
    offsets = {
        int(moment.astimezone(tz).utcoffset().total_seconds() // 60)
        for moment in (start, end, start + (end - start) / 2, end - timedelta(days=1))
    }
    return offsets.pop() if len(offsets) == 1 else None


def _sqlite_local(field, minutes):
    return Func(F(field), Value(f"{minutes:+d} minutes"), function="datetime", output_field=CharField())


def _fast(start, end):
    if connection.vendor != "sqlite":
        return None
    return fixed_offset_minutes(start, end)


def month_key(field, start, end):
    """'YYYY-MM' metni (SQLite hızlı yol) veya ayın başı datetime (standart yol)."""
    minutes = _fast(start, end)
    if minutes is None:
        return TruncMonth(field), False
    return Substr(_sqlite_local(field, minutes), 1, 7), True


def weekday_hour(field, start, end):
    """(ISO haftanın günü 1=Pzt..7=Paz, saat 0..23) ifadeleri."""
    minutes = _fast(start, end)
    if minutes is None:
        return ExtractIsoWeekDay(field), ExtractHour(field)
    local = _sqlite_local(field, minutes)
    # strftime('%w'): 0=Pazar ... 6=Cumartesi → ISO'ya çevrilir: ((w + 6) % 7) + 1
    sunday_based = Cast(Func(Value("%w"), local, function="strftime"), IntegerField())
    iso_weekday = (sunday_based + Value(6)) % Value(7) + Value(1)
    hour = Cast(Func(Value("%H"), local, function="strftime"), IntegerField())
    return iso_weekday, hour
