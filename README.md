# AdriTurn

תור המתנה לאדריכל — שני קבצי exe (לקוח + בקרה) שרצים מתוך תיקיה משותפת ברשת.

## מבנה

```
AdriTurn/
  client.exe          # אחרי בנייה
  controller.exe       # אחרי בנייה
  config/
    options.json        # רשימות לתפריטים הנפתחים (עמדה / משימה / מדינה)
  data/
    state.json           # מצב התור המשותף (נוצר/מתעדכן אוטומטית)
```

קובץ `usernames.json` (מיפוי שם משתמש -> שם תצוגה) נמצא בנתיב מוחלט קבוע,
מוגדר ב-`shared/paths.py` (`USERNAMES_JSON_PATH`) — יש לעדכן שם את הנתיב האמיתי
לפני הבנייה.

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
