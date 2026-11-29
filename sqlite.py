import sqlite3

connection=sqlite3.connect('student.db')

cursor=connection.cursor()

table_info='''CREAte Table STUDENT(NAME VARCHAR(25),
                                    CLASS VARCHAR(25),
                                    SECTION VARCHAR(25),
                                    MARKS INT)'''

cursor.execute(table_info)

cursor.execute('''INSERT INTO STUDENT VALUES('HARSH','GenAI','A',98)''')
cursor.execute('''INSERT INTO STUDENT VALUES('VAISHALI','Data Science','A',95)''')



print('The inserted Records are :')

data= cursor.execute('''SELECT * FROM STUDENT''')

for row in data:
    print(row)

connection.commit()
connection.close()
