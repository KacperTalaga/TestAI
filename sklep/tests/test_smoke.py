"""Test dymny — sprawdza, że projekt i baza testowa wstają poprawnie."""

from decimal import Decimal

import pytest

from sklep.models import Klient


def test_import_modeli_dziala():
    assert Klient._meta.app_label == "sklep"


@pytest.mark.django_db
def test_baza_testowa_dziala():
    klient = Klient.objects.create(
        imie="Anna", nazwisko="Kowalska", saldo=Decimal("0.00")
    )

    assert Klient.objects.count() == 1
    assert klient.nazwa_pelna == "Anna Kowalska"
