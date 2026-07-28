"""Model domenowy hurtowni materiałów budowlanych.

Cała logika biznesowa (przejścia statusów, rezerwacje, wyliczenia kwot)
znajduje się w metodach i property modeli — to one są przedmiotem testów.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models

GROSZ = Decimal("0.01")
PROCENT = Decimal("100")
DOMYSLNA_STAWKA_VAT = Decimal("23.00")
LIMIT_KUPIECKI = Decimal("5000.00")


# Progi rabatu hurtowego: (minimalna wartość zamówienia, rabat w procentach).
# Uporządkowane malejąco — pierwszy osiągnięty próg wygrywa.
PROGI_RABATOWE = (
    (Decimal("10000.00"), Decimal("8.00")),
    (Decimal("5000.00"), Decimal("5.00")),
    (Decimal("1000.00"), Decimal("3.00")),
)


def zaokraglij_do_groszy(kwota):
    """Zaokrągla kwotę do dwóch miejsc po przecinku (w górę od połowy)."""
    return Decimal(kwota).quantize(GROSZ, rounding=ROUND_HALF_UP)


class StatusZamowienia(models.TextChoices):
    NOWE = "NOWE", "Nowe"
    W_REALIZACJI = "W_REALIZACJI", "W realizacji"
    SKOMPLETOWANE = "SKOMPLETOWANE", "Skompletowane"
    ZREALIZOWANE = "ZREALIZOWANE", "Zrealizowane"
    ANULOWANE = "ANULOWANE", "Anulowane"


class StatusPlatnosci(models.TextChoices):
    NIEZAPLACONA = "NIEZAPLACONA", "Niezapłacona"
    CZESCIOWO = "CZESCIOWO", "Zapłacona częściowo"
    ZAPLACONA = "ZAPLACONA", "Zapłacona"


class Klient(models.Model):
    """Kontrahent hurtowni wraz z saldem rozrachunków."""

    imie = models.CharField(max_length=60)
    nazwisko = models.CharField(max_length=80)
    saldo = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        verbose_name = "Klient"
        verbose_name_plural = "Klienci"

    def __str__(self):
        return f"{self.imie} {self.nazwisko}"

    @property
    def nazwa_pelna(self):
        return f"{self.imie} {self.nazwisko}"

    def aktualizuj_saldo(self, kwota):
        """Zmienia saldo klienta o podaną kwotę (dodatnią lub ujemną).

        Zwraca nowe saldo. Rzuca ValueError dla zerowej zmiany.
        """
        kwota = Decimal(kwota)
        if kwota == 0:
            raise ValueError("Kwota zmiany salda nie może być zerowa.")

        self.saldo = zaokraglij_do_groszy(self.saldo + kwota)
        return self.saldo

    def czy_zadluzony(self):
        return self.saldo < 0

    @property
    def dostepny_limit(self):
        """Ile klient może jeszcze zamówić w ramach limitu kupieckiego."""
        return zaokraglij_do_groszy(LIMIT_KUPIECKI + self.saldo)

    def czy_moze_zamowic(self, kwota):
        """Czy zamówienie na podaną kwotę mieści się w limicie kupieckim."""
        kwota = Decimal(kwota)
        if kwota <= 0:
            raise ValueError("Kwota zamówienia musi być dodatnia.")
        return kwota <= self.dostepny_limit



class Towar(models.Model):
    """Pozycja katalogowa — cena netto i stawka VAT."""

    kod = models.CharField(max_length=20, unique=True)
    nazwa = models.CharField(max_length=120)
    cena_netto = models.DecimalField(max_digits=10, decimal_places=2)
    stawka_vat = models.DecimalField(
        max_digits=5, decimal_places=2, default=DOMYSLNA_STAWKA_VAT
    )

    class Meta:
        verbose_name = "Towar"
        verbose_name_plural = "Towary"

    def __str__(self):
        return f"{self.kod} — {self.nazwa}"

    @property
    def kwota_vat(self):
        """Kwota podatku VAT dla jednej sztuki."""
        return zaokraglij_do_groszy(self.cena_netto * self.stawka_vat / PROCENT)

    @property
    def cena_brutto(self):
        """Cena jednostkowa powiększona o VAT."""
        return zaokraglij_do_groszy(self.cena_netto + self.kwota_vat)


class PozycjaMagazynowa(models.Model):
    """Stan magazynowy towaru wraz z rezerwacjami."""

    towar = models.OneToOneField(
        Towar, on_delete=models.CASCADE, related_name="pozycja_magazynowa"
    )
    ilosc = models.PositiveIntegerField(default=0)
    ilosc_zarezerwowana = models.PositiveIntegerField(default=0)
    stan_minimalny = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Pozycja magazynowa"
        verbose_name_plural = "Pozycje magazynowe"

    def __str__(self):
        return f"{self.towar.kod}: {self.ilosc} szt."

    @property
    def ilosc_dostepna(self):
        """Ilość, którą można jeszcze zarezerwować."""
        return self.ilosc - self.ilosc_zarezerwowana

    def zarezerwuj(self, ilosc):
        """Rezerwuje podaną ilość towaru na potrzeby zamówienia."""
        ilosc = self._sprawdz_ilosc(ilosc)
        if ilosc > self.ilosc_dostepna:
            raise ValueError(
                f"Brak wystarczającego stanu: dostępne {self.ilosc_dostepna}, "
                f"żądane {ilosc}."
            )

        self.ilosc_zarezerwowana += ilosc
        return self.ilosc_dostepna

    def zwolnij_rezerwacje(self, ilosc):
        """Zdejmuje wcześniejszą rezerwację (np. po anulowaniu zamówienia)."""
        ilosc = self._sprawdz_ilosc(ilosc)
        if ilosc > self.ilosc_zarezerwowana:
            raise ValueError(
                f"Nie można zwolnić {ilosc} szt. — zarezerwowano "
                f"{self.ilosc_zarezerwowana}."
            )

        self.ilosc_zarezerwowana -= ilosc
        return self.ilosc_dostepna

    def wydaj(self, ilosc):
        """Wydaje zarezerwowany towar z magazynu."""
        ilosc = self._sprawdz_ilosc(ilosc)
        if ilosc > self.ilosc_zarezerwowana:
            raise ValueError(
                f"Nie można wydać {ilosc} szt. — zarezerwowano "
                f"{self.ilosc_zarezerwowana}."
            )

        self.ilosc -= ilosc
        return self.ilosc

    def przyjmij(self, ilosc):
        """Przyjmuje dostawę na magazyn."""
        ilosc = self._sprawdz_ilosc(ilosc)
        self.ilosc += ilosc
        return self.ilosc

    def czy_ponizej_minimum(self):
        """Czy dostępny stan spadł poniżej progu minimalnego."""
        return self.ilosc_dostepna < self.stan_minimalny

    @staticmethod
    def _sprawdz_ilosc(ilosc):
        ilosc = int(ilosc)
        if ilosc <= 0:
            raise ValueError("Ilość musi być liczbą dodatnią.")
        return ilosc


class Zamowienie(models.Model):
    """Zamówienie klienta wraz z maszyną stanów realizacji."""

    numer = models.CharField(max_length=30, unique=True)
    klient = models.ForeignKey(
        Klient, on_delete=models.PROTECT, related_name="zamowienia"
    )
    status = models.CharField(
        max_length=20, choices=StatusZamowienia.choices, default=StatusZamowienia.NOWE
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Zamówienie"
        verbose_name_plural = "Zamówienia"

    def __str__(self):
        return f"{self.numer} ({self.get_status_display()})"

    @property
    def wartosc_netto(self):
        """Suma wartości pozycji po uwzględnieniu rabatów."""
        suma = sum(
            (pozycja.wartosc_z_rabatem for pozycja in self.pozycje.all()),
            Decimal("0.00"),
        )
        return zaokraglij_do_groszy(suma)

    @property
    def wartosc_bez_rabatow(self):
        """Suma wartości pozycji przed naliczeniem rabatów."""
        suma = sum(
            (pozycja.wartosc_netto for pozycja in self.pozycje.all()),
            Decimal("0.00"),
        )
        return zaokraglij_do_groszy(suma)

    @property
    def czy_zamkniete(self):
        return self.status in {
            StatusZamowienia.ZREALIZOWANE,
            StatusZamowienia.ANULOWANE,
        }

    def rabat_progowy(self):
        """Zwraca rabat procentowy należny za wartość zamówienia."""
        wartosc = self.wartosc_bez_rabatow
        for prog, rabat in PROGI_RABATOWE:
            if wartosc >= prog:
                return rabat
        return Decimal("0.00")

    def zastosuj_rabat_progowy(self):
        """Nadaje wszystkim pozycjom rabat wynikający z wartości zamówienia.

        Rabat można naliczyć wyłącznie na zamówieniu w statusie NOWE.
        Zwraca zastosowany rabat procentowy.
        """
        if self.status != StatusZamowienia.NOWE:
            raise ValueError(
                f"Rabat progowy można naliczyć tylko na zamówieniu NOWE "
                f"(obecnie: {self.status})."
            )

        rabat = self.rabat_progowy()
        for pozycja in self.pozycje.all():
            pozycja.ustaw_rabat(rabat)
            pozycja.save(update_fields=["rabat_procent"])
        return rabat

    def zatwierdz(self):
        """NOWE → W_REALIZACJI."""
        if self.status != StatusZamowienia.NOWE:
            raise ValueError(
                f"Zatwierdzić można tylko zamówienie w statusie NOWE "
                f"(obecnie: {self.status})."
            )
        if not self.pozycje.exists():
            raise ValueError("Nie można zatwierdzić zamówienia bez pozycji.")

        self.status = StatusZamowienia.W_REALIZACJI
        return self.status

    def skompletuj(self):
        """W_REALIZACJI → SKOMPLETOWANE."""
        if self.status != StatusZamowienia.W_REALIZACJI:
            raise ValueError(
                f"Skompletować można tylko zamówienie w realizacji "
                f"(obecnie: {self.status})."
            )

        self.status = StatusZamowienia.SKOMPLETOWANE
        return self.status

    def oznacz_zrealizowane(self):
        """SKOMPLETOWANE → ZREALIZOWANE."""
        if self.status != StatusZamowienia.SKOMPLETOWANE:
            raise ValueError(
                f"Zrealizować można tylko zamówienie skompletowane "
                f"(obecnie: {self.status})."
            )

        self.status = StatusZamowienia.ZREALIZOWANE
        return self.status

    def anuluj(self):
        """Anuluje zamówienie — poza zamówieniami już zrealizowanymi."""
        if self.status == StatusZamowienia.ZREALIZOWANE:
            raise ValueError("Nie można anulować zrealizowanego zamówienia.")
        if self.status == StatusZamowienia.ANULOWANE:
            raise ValueError("Zamówienie jest już anulowane.")

        self.status = StatusZamowienia.ANULOWANE
        return self.status


class PozycjaZamowienia(models.Model):
    """Wiersz zamówienia z zamrożoną ceną jednostkową i rabatem."""

    zamowienie = models.ForeignKey(
        Zamowienie, on_delete=models.CASCADE, related_name="pozycje"
    )
    towar = models.ForeignKey(Towar, on_delete=models.PROTECT, related_name="pozycje")
    ilosc = models.PositiveIntegerField()
    cena_jednostkowa = models.DecimalField(max_digits=10, decimal_places=2)
    rabat_procent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )

    class Meta:
        verbose_name = "Pozycja zamówienia"
        verbose_name_plural = "Pozycje zamówienia"

    def __str__(self):
        return f"{self.towar.kod} x {self.ilosc}"

    @property
    def wartosc_netto(self):
        """Wartość pozycji przed rabatem."""
        return zaokraglij_do_groszy(self.cena_jednostkowa * self.ilosc)

    @property
    def kwota_rabatu(self):
        """Wartość udzielonego rabatu."""
        return self.wartosc_netto - self.wartosc_z_rabatem

    @property
    def wartosc_z_rabatem(self):
        """Wartość pozycji po odjęciu rabatu procentowego."""
        mnoznik = (PROCENT - self.rabat_procent) / PROCENT
        return (self.wartosc_netto * mnoznik).quantize(GROSZ)

    def ustaw_rabat(self, rabat_procent):
        """Ustawia rabat procentowy w dozwolonym zakresie 0–100%."""
        rabat_procent = Decimal(rabat_procent)
        if rabat_procent < 0 or rabat_procent > PROCENT:
            raise ValueError("Rabat musi mieścić się w przedziale 0–100%.")

        self.rabat_procent = rabat_procent
        return self.rabat_procent


class Faktura(models.Model):
    """Faktura wystawiona do zamówienia wraz z rozliczeniem wpłat."""

    numer = models.CharField(max_length=30, unique=True)
    zamowienie = models.OneToOneField(
        Zamowienie, on_delete=models.PROTECT, related_name="faktura"
    )
    kwota_do_zaplaty = models.DecimalField(max_digits=12, decimal_places=2)
    kwota_zaplacona = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    status_platnosci = models.CharField(
        max_length=20,
        choices=StatusPlatnosci.choices,
        default=StatusPlatnosci.NIEZAPLACONA,
    )

    class Meta:
        verbose_name = "Faktura"
        verbose_name_plural = "Faktury"

    def __str__(self):
        return f"{self.numer} ({self.get_status_platnosci_display()})"

    @property
    def pozostalo_do_zaplaty(self):
        return zaokraglij_do_groszy(self.kwota_do_zaplaty - self.kwota_zaplacona)

    def zaplac(self, kwota):
        """Księguje wpłatę i przelicza status płatności.

        Zwraca nowy status. Rzuca ValueError dla wpłaty niedodatniej,
        przekraczającej pozostałą należność lub gdy faktura jest już opłacona.
        """
        kwota = Decimal(kwota)
        if kwota <= 0:
            raise ValueError("Kwota wpłaty musi być dodatnia.")
        if self.status_platnosci == StatusPlatnosci.ZAPLACONA:
            raise ValueError("Faktura jest już w całości zapłacona.")
        if kwota > self.pozostalo_do_zaplaty:
            raise ValueError(
                f"Wpłata {kwota} przekracza pozostałą należność "
                f"{self.pozostalo_do_zaplaty}."
            )

        self.kwota_zaplacona = zaokraglij_do_groszy(self.kwota_zaplacona + kwota)
        if self.kwota_zaplacona >= self.kwota_do_zaplaty:
            self.status_platnosci = StatusPlatnosci.ZAPLACONA
        else:
            self.status_platnosci = StatusPlatnosci.CZESCIOWO
        return self.status_platnosci
