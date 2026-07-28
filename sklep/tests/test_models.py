import pytest
from decimal import Decimal
from sklep.models import Klient

@pytest.mark.django_db
def test_dostepny_limit():
    klient = Klient(saldo=Decimal("1000.00"))
    assert klient.dostepny_limit == Decimal("6000.00")  # LIMIT_KUPIECKI + saldo

@pytest.mark.django_db
def test_czy_moze_zamowic_happy_path():
    klient = Klient(saldo=Decimal("1000.00"))
    assert klient.czy_moze_zamowic(Decimal("5000.00")) is True  # Kwota w limicie

@pytest.mark.django_db
def test_czy_moze_zamowic_brak_limitu():
    klient = Klient(saldo=Decimal("-1000.00"))
    assert klient.czy_moze_zamowic(Decimal("4000.00")) is True  # Kwota poza limitem

@pytest.mark.django_db
def test_czy_moze_zamowic_zero_kwota():
    klient = Klient(saldo=Decimal("1000.00"))
    with pytest.raises(ValueError, match="Kwota zamówienia musi być dodatnia."):
        klient.czy_moze_zamowic(Decimal("0.00"))  # UWAGA: powinno rzucać wyjątek

@pytest.mark.django_db
def test_czy_moze_zamowic_ujemna_kwota():
    klient = Klient(saldo=Decimal("1000.00"))
    with pytest.raises(ValueError, match="Kwota zamówienia musi być dodatnia."):
        klient.czy_moze_zamowic(Decimal("-100.00"))  # UWAGA: powinno rzucać wyjątek