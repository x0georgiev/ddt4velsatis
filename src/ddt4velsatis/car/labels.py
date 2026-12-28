"""Bulgarian names for the French fault names of the ECU database.

The page shows the French original below each name, because some abbreviations
in the database are not explained anywhere and their translation is a best guess.
"""
import re

_ENGINE = {
    "Capteur masse air": "Дебитомер",
    "Capteur pédale piste 1": "Сензор за педала на газта, писта 1",
    "Capteur pédale piste 2": "Сензор за педала на газта, писта 2",
    "Capteur position vanne EGR": "Сензор за положение на EGR клапана",
    "Capteur pression atmosphérique": "Сензор за атмосферно налягане",
    "Capteur pression carburant": "Сензор за налягане в горивната рейка",
    "Capteur pression suralimentation": "Сензор за налягане на турбото",
    "Capteur température air": "Сензор за температура на въздуха",
    "Capteur température carburant": "Сензор за температура на горивото",
    "Capteur température eau": "Сензор за температура на охладителната течност",
    "Clef après contact": "Сигнал за включен контакт",
    "Contrôleur 1 CAN": "CAN контролер 1",
    "Contrôleur 2 CAN": "CAN контролер 2",
    "Convertisseur analogique / digital": "Аналогово-цифров преобразувател",
    "Débit en power-latch": "Подаване на гориво при изключване",
    "Demande de débit externe": "Външна заявка за количество гориво",
    "Détection d'eau dans le gazole": "Вода в дизеловото гориво",
    "EEPROM et configuration": "EEPROM и конфигурация",
    "Electrovanne pression carburant": "Регулатор на налягането на горивото",
    "Fonction climatisation": "Функция климатик",
    "Fonction RV/LV": "Темпомат / ограничител на скоростта",
    "IMA": "Корекционни кодове на дюзите (IMA)",
    "Injecteur numéro 1": "Дюза 1",
    "Injecteur numéro 2": "Дюза 2",
    "Injecteur numéro 3": "Дюза 3",
    "Injecteur numéro 4": "Дюза 4",
    "Microcontrôleur": "Микроконтролер",
    "Panne non référencée": "Неописана грешка",
    "Plausibilité Capteur arbre à cames / capteur régime moteur":
        "Сензор разпределителен вал / сензор колянов вал, недостоверен сигнал",
    "Plausibilité pression carburant": "Налягане на горивото, недостоверна стойност",
    "Plausibilité régime moteur": "Обороти на двигателя, недостоверен сигнал",
    "Raté de combustion": "Пропуски при горенето (misfire)",
    "Régulateur courant électrovanne pression carburant": "Управление по ток на регулатора на налягането на горивото",
    "Régulateur de tension stabilisée": "Стабилизатор на напрежение",
    "Relais chaudière": "Реле на допълнителното отопление",
    "Relais GEPDA (F9Q790)": "Реле на помпата на хидравличния усилвател (F9Q790)",
    "Relais GMV1": "Реле на вентилатора на радиатора 1",
    "Relais GMV2": "Реле на вентилатора на радиатора 2",
    "Relais pompe basse pression": "Реле на горивната помпа ниско налягане",
    "Relais pré-post chauffage": "Реле на подгревните свещи",
    "Relais principal": "Главно реле",
    "Relais thermoplongeur 1": "Реле на подгревателя на охладителната течност 1",
    "Relais thermoplongeur 2": "Реле на подгревателя на охладителната течност 2",
    "Relais thermoplongeur 3": "Реле на подгревателя на охладителната течност 3",
    "Signal embrayage": "Сигнал от съединителя",
    "Signal marche arrière": "Сигнал за задна предавка",
    "Signal vitesse véhicule": "Сигнал за скорост на автомобила",
    "Signaux freins": "Сигнали от спирачния педал",
    "Status relais pré-post chauffage": "Състояние на релето на подгревните свещи",
    "Swirl": "Вихрови клапи (Swirl)",
    "Tension alimentation capteurs 1": "Захранващо напрежение на сензорите 1",
    "Tension alimentation capteurs 2": "Захранващо напрежение на сензорите 2",
    "Tension batterie": "Напрежение на акумулатора",
    "Tension condensateur 1": "Напрежение на кондензатор 1",
    "Vanne EGR": "EGR клапан",
    "Verlog": "Имобилайзер",
    "Volet d'admission": "Дроселова клапа",
    "Voyant gravité 1": "Контролна лампа, степен 1",
    "Voyant gravité 2": "Контролна лампа, степен 2",
    "Voyant MIL": "Лампа „Check Engine“ (MIL)",
    "Voyant pré-post chauffage": "Лампа на подгревните свещи",
    "Voyant température eau": "Лампа за температура на охладителната течност",
    "Waste gate (suralimentation)": "Управление на турбото (Wastegate)",
}

_ABS = {
    "Sous-tension": "Ниско захранващо напрежение",
    "Surtension": "Високо захранващо напрежение",
    "Pompe hydraulique": "Хидравлична помпа",
    "Hardware calculateur": "Хардуер на управляващия блок",
    "Cohérence contact feux de stop": "Стоп машинка, несъответствие",
    "Erreur calib. capteur ESP": "Грешка в калибровката на ESP сензор",
    "Plausibilité interne calculateur": "Вътрешна грешка на управляващия блок",
    "Réponse BOOSTER": "Реакция на серво усилвателя на спирачките",
    "CAN - bus off": "CAN шина изключена",
    "CAN - trames INJ": "CAN: съобщения от двигателя",
    "CAN - trames BVA": "CAN: съобщения от автоматичната скоростна кутия",
    "CAN - trames UCH": "CAN: съобщения от UCH",
    "CAN - trame EABS": "CAN: съобщение EABS",
    "CAN - trames ACC": "CAN: съобщения от адаптивния темпомат (ACC)",
    "CAN privé - bus off": "Вътрешна CAN шина изключена",
    "CAN privé - trames angle volant": "Вътрешен CAN: сензор за ъгъл на волана",
    "CAN privé - trames cluster": "Вътрешен CAN: ESP сензорен блок",
    "CLUSTER - défaut interne": "ESP сензорен блок, вътрешна грешка",
    "CLUSTER - défaut électrique accél latérale": "Сензор за странично ускорение, електрическа неизправност",
    "CLUSTER - défaut signal accél latérale": "Сензор за странично ускорение, грешен сигнал",
    "CLUSTER - défaut électrique vitesse lacet": "Сензор за завъртане (yaw), електрическа неизправност",
    "CLUSTER - défaut signal vitesse lacet": "Сензор за завъртане (yaw), грешен сигнал",
    "CLUSTER - défaut alimentation": "ESP сензорен блок, захранване",
    "CLUSTER - défaut plausibilité accél. ou lacet": "ESP сензорен блок, недостоверен сигнал",
    "Défaut continu AYC": "Постоянна грешка на ESP регулирането (AYC)",
    "ANGLE VOLANT - défaut interne": "Сензор за ъгъл на волана, вътрешна грешка",
    "ANGLE VOLANT - défaut signal": "Сензор за ъгъл на волана, грешен сигнал",
    "ANGLE VOLANT - défaut identificateur": "Сензор за ъгъл на волана, грешен идентификатор",
    "Capteur pression 1 - électrique": "Сензор за спирачно налягане 1, електрическа неизправност",
    "Capteurs pression - plausibilité": "Сензори за спирачно налягане, недостоверен сигнал",
    "Alimentation capteurs - hors vitesse roue": "Захранване на сензорите (без ABS сензорите)",
    "BOOSTER - déplacement pédale - électrique": "Серво усилвател: ход на педала, електрическа неизправност",
    "BOOSTER - déplacement pédale - plausibilité": "Серво усилвател: ход на педала, недостоверен сигнал",
    "BOOSTER solénoide ou EV": "Серво усилвател: електромагнитен клапан",
    "BOOSTER - micro switch - électrique": "Серво усилвател: микропревключвател, електрическа неизправност",
    "BOOSTER - micro switch - plausibilité": "Серво усилвател: микропревключвател, недостоверен сигнал",
    "Défaut capteur température": "Температурен сензор",
    "Défaut booster sur consigne ACC": "Серво усилвател: заявка от адаптивния темпомат (ACC)",
    "Absence prog index tachy": "Не е програмиран индексът на скоростомера",
    "Absence prog configuration véhicule": "Не е програмирана конфигурацията на автомобила",
    "Absence prog options véhicule": "Не са програмирани опциите на автомобила",
    "Absence prog calibration ABS-ESP": "Не е програмирана калибровката на ABS/ESP",
    "Erreur checksum EEPROM": "Грешна контролна сума на EEPROM",
    "LIS - codage BVM BVA incorrect": "Грешно кодиран тип скоростна кутия (LIS)",
    "LIS CAN - plausibilité données INJ": "LIS CAN: недостоверни данни от двигателя",
    "LIS CAN - valeur indisponible sur INJ": "LIS CAN: липсва стойност от двигателя",
    "LIS CAN - couple demandé non réalisable": "LIS CAN: заявеният въртящ момент е непостижим",
    "LIS CAN - inter système ACC": "LIS CAN: връзка с адаптивния темпомат (ACC)",
    "LIS CAN - boucle de décélération ACC": "LIS CAN: регулиране на забавянето от ACC",
    "LIS CAN - plausibilité EABS": "LIS CAN: недостоверни данни EABS",
}
for _code, _wheel in (("AVG", "преден ляв"), ("AVD", "преден десен"), ("ARG", "заден ляв"), ("ARD", "заден десен")):
    _ABS["Défaut électrique - capteur " + _code] = f"ABS сензор {_wheel}, електрическа неизправност"
    _ABS["Défaut plausibilité - capteur " + _code] = f"ABS сензор {_wheel}, недостоверен сигнал"
    _ABS["Défaut double fréquence - capteur " + _code] = f"ABS сензор {_wheel}, двойна честота"
    _ABS["Cible magnétique " + _code] = f"Магнитен ABS пръстен, {_wheel}"

_AIRBAG = {
    "Alimentation du calculateur": "Захранване на управляващия блок на еърбега",
    "Capteur Position Siege Avant Conducteur": "Сензор за положение на шофьорската седалка",
    "PPV conducteur": "Обтегач на колана, водач (PPV)",
    "PPV passager (pour X73)": "Обтегач на колана, пътник (PPV)",
    "PPB CDC en série avec enrouleur arrière cote CDC": "Обтегач на закопчалката и заден колан, страна водач (PPB)",
    "PPB PSG en série avec enrouleur arrière coté PSG": "Обтегач на закопчалката и заден колан, страна пътник (PPB)",
    "AirBag Frontal Passager Adaptatif Niveau 1": "Преден еърбег пътник, степен 1",
    "AirBag Frontal Passager Adaptatif Niveau 2": "Преден еърбег пътник, степен 2",
    "AirBag Frontal Conducteur Adaptatif Niveau 1": "Преден еърбег водач, степен 1",
    "AirBag Frontal Conducteur Adaptatif Niveau 2": "Преден еърбег водач, степен 2",
    "AirBag Rideau Conducteur": "Еърбег завеса, страна водач",
    "AirBag Rideau Passager": "Еърбег завеса, страна пътник",
    "AirBag Lateral Thorax Avant Conducteur": "Страничен еърбег, водач",
    "AirBag Lateral Thorax Avant Passager": "Страничен еърбег, пътник",
    "AirBag Latéral Thorax AR côté CDC": "Заден страничен еърбег, страна водач",
    "AirBag Latéral Thorax AR côté PSG": "Заден страничен еърбег, страна пътник",
    "Ligne 15": "Запалителна верига 15",
    "Ligne 16": "Запалителна верига 16",
    "Cle d'inhibition": "Ключ за изключване на еърбега",
    "Changement etat clé d'inhibition": "Променено положение на ключа за изключване на еърбега",
    "Satellite lateral avant conducteur": "Страничен сензор за удар, водач",
    "Satellite lateral avant passager": "Страничен сензор за удар, пътник",
    "Liaison High-G pour la fonction BIS (réservé X73)": "Връзка High-G за функция BIS",
    "Voyant défaut AIRBAG par TdB via CAN": "Лампа за грешка на еърбега в таблото (CAN)",
    "Voyant AIRBAG_OFF par TdB via CAN": "Лампа за изключен еърбег в таблото (CAN)",
    "Configuration satellites": "Конфигурация на сензорите за удар",
    "Configuration Ligne de MAF": "Конфигурация на запалителните вериги",
    "Réseau CAN": "CAN мрежа",
    "Configuration cote de direction": "Конфигурация ляв / десен волан",
    "MaF verrouillé par diagnostique": "Задействането е блокирано от диагностиката",
    "Calculateur à changer apres MaF": "Управляващият блок трябва да се смени след задействане",
}

# The body computer flags most faults twice: "Défaut X" now and "Défaut mémo. X" stored.
# Both spellings must get the same name, so that the page shows the fault once.
_SHORT_12V = "късо към +12 V"
_BODY = {}


def _body(name, *originals):
    for original in originals:
        _BODY[original] = name


_body("Стоп светлина, лява", "Défaut feu stop gauche", "Défaut mémo. feu stop gauche")
_body("Стоп светлина, дясна", "Défaut feu stop droit", "Défaut mémo. feu stop droit")
_body("Осветление на регистрационния номер", "Défaut plaque de police", "Défaut mémo. plaque de police")
_body("Сигнал за грешка от еърбега", "Défaut airbag", "Défaut mémo. airbag")
_body("Захранване на моторчетата на централното заключване", "Défaut alimentation moteurs CPE")
_body("Блокировка пок. 2: сигнал за наличие на карта",
      "Défaut liaison présence carte verr Géné 2", "Défaut mémo. liaison pres. carte verr Géné 2")
_body("Връзка с чистачките (насрещни)", "Défaut liaison essuyage antagoniste", "Défaut mémo liaison essuyage antagoniste")
_body("Връзка с чистачките", "Défaut liaison essuyage", "Defaut mémo liaison essuyage")
_body("Задвижване на блокировката", "Défaut actionneur verrou Géné 2 et 3", "Défaut mémo. actionneur verrou")
_body("Захранване на мигачите", "Défaut alimentation clignotant", "Défaut mémo. alim. clignotant")
_body("Крайно положение на задната чистачка",
      "Défaut Arrêt fixe essuyage arrière", "Défaut mémo. arrêt fixe essuyage arrière")
_body("Крайно положение на предните чистачки",
      "Défaut Arrêt fixe essuyage avant", "Défaut mémo. arrêt fixe essuyage avant")
_body("Сензор за дъжд (паралелна връзка)",
      "Défaut Capteur de pluie parallèle", "Défaut mémo. Capteur de pluie parallèle")
_body("Сензор за дъжд (серийна връзка)", "Défaut Capteur de pluie série", "Défaut mémo. Capteur de pluie série")
for _now, _stored, _part in (
    ("sortie relais alim temporisée", "relais alim. temporisée", "Реле на захранването със закъснение"),
    ("sortie relais APC", "relais APC", "Реле „контакт“ (APC)"),
    ("sortie relais CPE OFF", "relais CPE OFF", "Реле на централното заключване OFF"),
    ("sortie relais CPE ON", "relais CPE ON", "Реле на централното заключване ON"),
    ("sortie relais démarreur", "relais démarreur", "Реле на стартера"),
    ("sortie relais essuyage AR", "relais essuyage AR", "Реле на задната чистачка"),
    ("sortie relais essuyage AV", "relais essuyage AV", "Реле на предните чистачки"),
    ("sortie relais essuyage GV PV", "relais essuyage GV PV", "Реле за скоростите на чистачките"),
    ("sortie relais lave projecteur", "relais lave projecteur", "Реле на пръскалките за фаровете"),
    ("sortie relais running code", "relais running code", "Реле дневни светлини (къси)"),
    ("sortie relais running lanterne", "relais running lanterne", "Реле дневни светлини (габарити)"),
    ("sortie relais servitude", "relais servitude", "Реле на допълнителните консуматори"),
    ("sortie gache hayon", "sortie gache hayon", "Ключалка на багажника"),
):
    _body(f"{_part}, {_SHORT_12V}", "Défaut CC au 12 V " + _now, "Défaut mémo. CC 12 V " + _stored)
_body("Мотор на блокировката на волана, прекъсване или късо", "Défaut CO CC moteur DAV", "Défaut mémo. CO CC moteur DAV")
_body("EEPROM памет", "Défaut EEPROM", "Défaut mémo. EEPROM")
_body("Предпазител габарити, дясно", "Défaut fusible lanterne droite", "Défaut mémo. fusible lanterne droite")
_body("Предпазител габарити, ляво", "Défaut fusible lanterne gauche", "Défaut mémo. fusible lanterne gauche")
_body("Предпазител стоп светлини", "Défaut fusible stop", "Défaut mémo. fusible stop")
_body("Блокировка пок. 2: interlock по време на движение",
      "Défaut interlock en roulant verr Géné 2", "Défaut mémo. interlock en roulant verr Géné 2")
_body("Блокировка пок. 2: вътрешна електронна грешка",
      "Défaut interne électronique verr Géné 2", "Défaut mémo. interne électronique verr Géné 2")
for _now, _stored, _door in (
    ("arrière droite", "ar droite", "задна дясна врата"), ("arrière gauche", "ar gauche", "задна лява врата"),
    ("avant droite", "av droite", "предна дясна врата"), ("avant gauche", "av gauche", "предна лява врата"),
):
    for _kind, _problem in (("CC", "късо съединение"), ("CO", "прекъсната верига")):
        _body(f"Инфрачервен сензор в дръжката, {_door}, {_problem}",
              f"Défaut IR poignée {_now} {_kind}", f"Défaut mémo. IR poignée {_stored} {_kind}")
_body("Крушки на мигачите", "Défaut lampes clignotant", "Défaut mémo. lampes clignotant")
_body("Габарити", "Défaut lanterne", "Défaut mémo. lanterne")
_body("Индикатор на детското заключване", "Défaut LED_SECU_ENFANT", "Défaut mémo. LED_SECU_ENFANT")
_body("Детско заключване", "Défaut sécurité enfant", "Défaut mémo. sécurité enfant")
_body("Блокировка пок. 3: лека електронна грешка",
      "Défaut mineur électronique verr Géné 3", "Défaut mémo. mineur électronique verr Géné 3")
_body("Реле „контакт“ (APC)", "Défaut relais APC", "Défaut mémo. relais APC")
_body("Ключ за вкарана докрай карта, заял", "Défaut mémo. switch carte en butée coincée à 1")
_body("Ключ за наличие на карта, повреден или прекъсната верига", "Défaut mémo. switch presence carte HS ou CO")
_body("Блокировка пок. 2: ключ interlock", "Défaut switch interlock verr Géné 2", "Défaut mémo. switch interlock verr Géné 2")
_body("Блокировка пок. 2: ключ за зареден език",
      "Défaut switch pène armé verr Géné 2", "Défaut mémo. switch pène armé verr Géné 2")
_body("Блокировка пок. 2: ключ за прибран език",
      "Défaut switch pène rentré verr Géné 2", "Défaut mémo. switch pène rentré verr Géné 2")
_body("Мотор на чистачките (насрещни), претоварен",
      "Défaut moteur essuyage anta. en surcharge", "Défaut mémo. système essuyage anta. en surcharge")
_body("Мотор на чистачките (насрещни), блокирал",
      "Défaut moteur essuyage anta. bloqué", "Défauts mémo. Moteur système essuyage anta. bloqué")
_body("Система на чистачките (насрещни)",
      "Défaut système essuyage antagoniste", "Défauts mémo. Moteur système essuyage anta.")
_body("Връзка от UCH към четеца на карта", "Défaut TX UCH Lecteur", "Défaut mémo. TX UCH Lecteur")
_body("Липсва сигнал за скорост на автомобила",
      "Défaut vitesse véhicule indisponible", "Défaut mémo. vitesse véhicule indisponible")
_body("Грешен сигнал за скорост на автомобила", "Défaut vitesse véhicule érronée")
_body("Окабеляване на вратите и капаците, постоянно късо",
      "Défaut permanent CC- cablage ouvrants", "Défaut permanent CC- cablage ouvrant")
_body("Лампа за блокировката на волана", "Témoin défaut DAV", "Témoin défaut DAV mémorisé")
_body("Индикатор на централното заключване", "Défaut led CPE", "Défaut mémo led cpe")
_body("Индикатор за готовност за стартиране", "Défaut led invit dem", "Défaut mémo led invit dem")
_body("Индикатор на имобилайзера", "Défaut led verlog", "Défaut mémo led verlog")
_body("Индикатор за работещ двигател", "Défaut led moteur tournant", "Défaut mémo moteur tournant")
_body("Връзка със защитата от прищипване", "Défaut liaison antipincement", "Défaut mémo liaison ap")
_body("Връзка с модула за памет", "Défaut liaison mémo", "Défaut mémo liaison mémo")
_body("Връзка със системата за налягане в гумите", "Défaut liaison SSPP", "Défaut mémo liaison SSPP")
_body("Бутон за заключване, натиснат при включване на контакта", "Défaut Bouton CPEF pressé à la montée APC")
_body("Бутон за отключване, натиснат при включване на контакта", "Défaut Bouton CPEO pressé à la montée APC")
_body("Сензор на съединителя, късо съединение", "Défaut capteur Embrayage en CC")
_body("Сензор на съединителя, прекъсната верига", "Défaut capteur Embrayage en CO")
_body("Сензор за неутрално положение (PM), късо съединение", "Défaut PM en CC")
_body("Сензор за неутрално положение (PM), прекъсната верига", "Défaut PM en CO")
_body("Грешка CMF", "Défaut CMF")
_body("Четецът на карта не отговаря", "Défaut Non réponse du lecteur")
_body("Изтощена батерия (резервна)", "Défaut Pile déchargée - reserve")
_body("Пълнене на ABS", "Défaut remplissage ABS")
_body("Напрежение извън обхват за мотора на блокировката на волана", "Défaut tension hors plage pour cde moteur DAV")
_body("Блокировката на волана не се вижда по CAN", "Défaut verrou colonne non vu sur CAN")

# Climate: "CO" is an open circuit, "CC" a short circuit. Stored copies say "mémo"
_CLIMATE = {}
for _part, _name in (
    ("Сензор за температура в купето", "sonde T intérieure"),
    ("Сензор за налягане на фреона", "capteur freon"),
    ("Сензор за температура на изпарителя", "sonde évapo"),
    ("Сензор за слънчева светлина", "capteur solaire"),
    ("Сензор за качество на въздуха (NO)", "NO tox"),
    ("Сензор за качество на въздуха (CO)", "CO tox"),
    ("Регулиране на компресора", "pilotage cyl"),
    ("Включване на компресора", "cde comp"),
    ("Отопляемо предно стъкло", "PBE"),
    ("Отопляемо задно стъкло", "LARC"),
    ("Положение на дясната смесителна клапа", "recopie mix. droit"),
    ("Положение на лявата смесителна клапа", "recopie mix. gauche"),
):
    for _kind, _problem in (("CO", "прекъсната верига"), ("CC", "късо съединение")):
        for _when in ("présent", "mémo"):
            _CLIMATE[f"{_kind} {_when} {_name}"] = f"{_part}, {_problem}"
# One name is written differently from the others
_CLIMATE["CO mémo recopie mixage droit"] = _CLIMATE.pop("CO mémo recopie mix. droit")
_CLIMATE.update({
    "panne présente capteur humidité": "Сензор за влажност",
    "panne mémo capteur humidité": "Сензор за влажност",
    "panne prés. moteur dégi": "Мотор на клапата за размразяване",
    "panne mémo moteur degi": "Мотор на клапата за размразяване",
    "panne prés. moteur pieds ventil": "Мотор на клапата крака/вентилация",
    "panne mémo moteur pieds ventil": "Мотор на клапата крака/вентилация",
    "panne prés. moteur mix droit": "Мотор на дясната смесителна клапа",
    "panne mémo moteur mix droit": "Мотор на дясната смесителна клапа",
    "panne prés. moteur mix gauche": "Мотор на лявата смесителна клапа",
    "panne mémo moteur mix gauche": "Мотор на лявата смесителна клапа",
    "panne prés. retour vitesse GMV": "Сигнал за оборотите на вентилатора в купето",
    "panne mémo retour vitesse GMV": "Сигнал за оборотите на вентилатора в купето",
    "panne prés. moteur de recyclage": "Мотор на клапата за рециркулация",
    "panne mémo moteur recyclage": "Мотор на клапата за рециркулация",
    "panne prés. défaut charge fréon": "Недостатъчно фреон",
    "panne mémo défaut charge fréon": "Недостатъчно фреон",
    "panne prés. zone configuration": "Памет с конфигурацията",
    "panne mémo zone configuration": "Памет с конфигурацията",
    "panne prés. zone calibration": "Памет с калибрирането",
    "panne mémo zone calibration": "Памет с калибрирането",
})
_DASHBOARD = {}
for _name, _part in (
    ("Niveau d huile co", "Сензор за ниво на маслото, прекъсната верига"),
    ("Niveau d huile cc", "Сензор за ниво на маслото, късо съединение"),
    ("Jauge carburant co", "Датчик за ниво на горивото, прекъсната верига"),
    ("Jauge carburant cc", "Датчик за ниво на горивото, късо съединение"),
    ("Débitmètre absence d information", "Няма сигнал за разхода на гориво"),
    ("Temperature d eau absence d info", "Няма сигнал за температурата на охладителната течност"),
):
    _DASHBOARD[_name] = _DASHBOARD[_name + " memo"] = _part
_TYRES = {"FlagVitesseManquante": "Липсва сигнал за скорост", "FlagBuzzerAbsent": "Зумерът не е открит",
          "FlagRécepteurAbsent": "Приемникът не е открит", "FlagMémoRécepteurAbsent": "Приемникът не е открит"}
for _name, _wheel in (("AVG", "предно ляво"), ("AVD", "предно дясно"), ("ARG", "задно ляво"), ("ARD", "задно дясно")):
    _TYRES["FlagCapteurManquant_" + _name] = f"Няма сигнал от сензора в гумата, {_wheel}"
    _TYRES["FlagMémoCapteurManquant_" + _name] = f"Няма сигнал от сензора в гумата, {_wheel}"
FLAG_FAULTS = {"29": _CLIMATE, "51": _DASHBOARD, "08": _TYRES}
_PARKING_BRAKE = {
    "Palette-Switch serrage (1216)": "Ръчка, контакт за затягане",
    "Palette-Switch desserrage (1216)": "Ръчка, контакт за освобождаване",
    "Palette-Switch analogique (1216)": "Ръчка, аналогов сигнал",
    "Palette-Liaison filaire voyant (1216)": "Ръчка, кабел на лампата",
    "Palette-Etats (1216)": "Ръчка, състояние",
    "Mode-veille": "Режим на заспиване",
    "Mode-logique usine Renault": "Заводски режим на Renault",
    "Mode-Desserrage de secours": "Аварийно освобождаване",
    "Mode-Absence de paramètres programmés": "Липсват програмирани параметри",
    "Mecanique-Montage cables freins": "Механика, монтаж на спирачните жила",
    "Mecanique-Force de serrage": "Механика, сила на затягане",
    "Mecanique-Détection odométrie": "Механика, засечено движение на автомобила",
    "IS-Defaillance réseau CAN": "CAN мрежа",
    "Panne multiple - FPA mode refuge": "Няколко грешки, спирачката е в авариен режим",
    "IS-Défaillance liée ECM": "Данни от блока на двигателя",
    "IS-Défaillance liée UCH (645)": "Данни от бордовия компютър (UCH)",
    "IS-Défaillance liée ABS": "Данни от ABS",
    "IS-Défaillance liée BVA": "Данни от автоматичната скоростна кутия",
    "Interne FPA-Pausibilité interne timeslice ou pile (1217)": "Блок на спирачката, вътрешна проверка",
    "Interne FPA-Microprocesseur ALU (1217)": "Блок на спирачката, микропроцесор",
    "Interne FPA-Défaut moteur (1217)": "Блок на спирачката, мотор",
    "Interne FPA-Capteur effort (1217)": "Блок на спирачката, сензор за сила",
    "Interne FPA-Capteur de pente (1217)": "Блок на спирачката, сензор за наклон",
    "Interne FPA-Calculateur (1217)": "Блок на спирачката, управляващ блок",
    "Interne FPA-Blocage moteur détecté (1217)": "Блок на спирачката, блокирал мотор",
    "Intensité moteur FPA": "Ток на мотора на спирачката",
    "Embrayage-Potentiomètre (1057)": "Сензор за положение на съединителя",
    "Alim-Sur tension (1531)": "Захранване, високо напрежение",
    "Alim-Sous tension (1531)": "Захранване, ниско напрежение",
    "Alim-Pendant freinage <7v (1531)": "Захранване, под 7 V при затягане",
}
_GEARBOX = {
    "0115 - température eau moteur": "Температура на охладителната течност",
    "0120 - volonté conducteur": "Сигнал от педала на газта",
    "0600 - CAN Injection": "CAN данни от блока на двигателя",
    "0700 - checksum": "Контролна сума на паметта",
    "0701 - bus CAN": "CAN мрежа",
    "0702 - tension APC": "Захранване след контакт",
    "0705 - C.M.F.": "Многофункционален превключвател (CMF)",
    "0708 - C.M.I.": "Превключвател за ръчен режим (CMI)",
    "0710 - température huile": "Температура на маслото",
    "0715 - capteur vitesse entrée": "Сензор за обороти на входа",
    "0720 - capteur vitesse sortie": "Сензор за обороти на изхода",
    "0736 - cohérence rapport R": "Недостоверно предавателно отношение, задна",
    "0740 - pontage convertisseur": "Блокировка на хидротрансформатора",
    "0762 - cohérence rapport S3": "Недостоверна предавка, клапан S3",
    "0780 - débrayage arrêt": "Разединяване при спрял автомобил",
    "0782 - blocage levier en P": "Блокировка на лоста в P",
    "0785 - défaut de passage": "Грешка при превключване",
    "1600 - CAN ABS": "CAN данни от ABS",
    "1601 - CAN ESP": "CAN данни от ESP",
    "1602 - CAN UCH": "CAN данни от бордовия компютър (UCH)",
}
_GEARBOX.update({f"073{gear} - cohérence rapport {gear}": f"Недостоверно предавателно отношение, {gear}. предавка"
                 for gear in range(1, 6)})
_GEARBOX.update({f"{code} - E.V. {valve}": f"Електромагнитен клапан {valve}" for code, valve in (
    ("0743", "SLU"), ("0745", "SLT"), ("0748", "SLS"), ("0753", "S1"), ("0758", "S2"), ("0763", "S3"),
    ("0768", "S4"), ("0773", "S5"))})
_OPTIONAL = {
    # Xenon headlights
    "Capteur ARrière": "Заден сензор за височина", "Capteur AVant": "Преден сензор за височина",
    "Calculateur": "Управляващ блок", "Actionneur": "Мотор за регулиране на фаровете",
    # Parking sensors
    "Defaut Capteur Exterieur Gauche": "Външен ляв сензор", "Defaut Capteur Interieur gauche": "Вътрешен ляв сензор",
    "Defaut Capteur Interieur Droit": "Вътрешен десен сензор", "Defaut Capteur Exterieur Droit": "Външен десен сензор",
    "Defaut calculateur": "Управляващ блок", "Defaut Buzzer": "Зумер",
    "Defaut Tension Capteur": "Захранване на сензорите", "Defaut Marche Arriere": "Сигнал за задна предавка",
    "Défaut LED": "Светодиод", "Défaut Push": "Бутон",
    # Adaptive cruise control
    "sous-tension": "Ниско напрежение", "surtension": "Високо напрежение",
    "défaut interne hardware": "Вътрешна хардуерна грешка", "défaut température SCU": "Температура на блока",
    "défaut hardware CAN": "CAN хардуер", "plausibilité données EEPROM": "Недостоверни данни в EEPROM",
    "accél véhicule en action moteur": "Ускорение при управление на двигателя",
    "accèl véhicule en action freins": "Ускорение при управление на спирачките",
    "donnée indisponible TdB": "Няма данни от арматурното табло",
    "donnée indisponible sur microswitch": "Няма данни от микропревключвателя",
    "donnée indisponible cluster": "Няма данни от арматурното табло",
    "donnée indisponible sur filament feu stop ou fusib": "Крушка или предпазител на стоп светлините",
    "donnée indisponible sur contact feu stop": "Контакт на стоп светлините",
    "donnée indisponible sur touche au volant": "Бутони на волана",
    "acquittement ACC par sous-systèmes": "Липсва потвърждение от другите системи",
    "status ACC incohérent": "Недостоверно състояние на системата",
    "offset vitesse de lacet": "Отклонение на сензора за завъртане",
    "radar désaligné en azimut": "Радарът е разместен настрани",
    # Additional heater
    "electronic control unit": "Управляващ блок", "voltage shutoff": "Изключване заради напрежението",
    "glow plug": "Подгревна свещ", "fuel pump": "Горивна помпа", "blower fan": "Вентилатор",
    "coolant sensor": "Сензор за охладителната течност", "overheat sensor": "Сензор за прегряване",
    "flame sensor": "Сензор за пламък", "flame off from min power": "Пламъкът угасва на ниска мощност",
    "flame off from medium power": "Пламъкът угасва на средна мощност",
    "overheat detected software level": "Прегряване, открито от програмата",
    "overheat detected hardware level": "Прегряване, открито от сензора",
    "overheat possible": "Възможно прегряване", "starttime exceeded": "Твърде дълго запалване",
    "start counter overrun - system locked": "Твърде много опити за запалване, блокирана система",
    "cold blow time exceeded": "Твърде дълго продухване",
    "overheat counter overrun - system locked": "Твърде много прегрявания, блокирана система",
}
for _short, _from in (("INJ", "блока на двигателя"), ("ESP", "ESP"), ("BVA", "автоматичната скоростна кутия"),
                      ("TdB", "арматурното табло"), ("Tableau de Bord", "арматурното табло"), ("UCH", "UCH")):
    _OPTIONAL[f"timeout trame {_short}"] = f"Не идват данни от {_from}"
    _OPTIONAL[f"plausibilité données {_short}"] = f"Недостоверни данни от {_from}"
    _OPTIONAL[f"données indisponibles {_short}"] = f"Няма данни от {_from}"

BULGARIAN = {**_ENGINE, **_ABS, **_AIRBAG, **_BODY, **_CLIMATE, **_DASHBOARD, **_TYRES, **_PARKING_BRAKE,
             **_GEARBOX, **_OPTIONAL}


def is_stored(name):
    """For the units that keep a second bit for a fault that has gone."""
    return "mémo" in name.lower() or "memo" in name.lower()


def fault_name(original):
    if re.match(r"ERR_[A-Z0-9]", original):  # self-tests of the airbag ECU
        return "Вътрешна грешка на управляващия блок"
    return BULGARIAN.get(original, original)
