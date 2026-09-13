# AdriTurn

תור המתנה לאדריכל — שני קבצי exe (לקוח + בקרה) שרצים מתוך תיקיה משותפת ברשת.

## מבנה

```
AdriTurn/
  client.exe          # אחרי בנייה
  controller.exe       # אחרי בנייה
  usernames.json       # מיפוי שם משתמש -> שם תצוגה
  config/
    options.json        # רשימות לתפריטים הנפתחים (עמדה / משימה / מדינה)
  data/
    state.json           # מצב התור המשותף (נוצר/מתעדכן אוטומטית)
```

`usernames.json` נמצא תמיד ליד קובצי ה-exe עצמם (בדיוק כמו `config/` ו-`data/`),
כך שהעתקת כל תיקיית `AdriTurn` לרשת המשותפת עובדת בלי צורך בהגדרת נתיב לכל מחשב.
מבנה הקובץ: מפתח = שם המשתמש בוינדוס, ערך = שם התצוגה (או המילה `ask` כדי
לבקש מהאדם להקליד את שמו — שימושי כשכמה אנשים חולקים אותו משתמש וינדוס):

```json
{
  "alonb": "אלון בן דור",
  "sharedpc1": "ask"
}
```

## הרצה בזמן פיתוח

```
pip install -r requirements.txt
python client/main.py
python controller/main.py
```

## בנייה ל-exe

```
pyinstaller build/client.spec
pyinstaller build/controller.spec
```

הקבצים יופיעו ב-`dist/client.exe` ו-`dist/controller.exe`. יש להעביר אותם
לתיקיית הרשת המשותפת, לצד `config/` ו-`data/`.
