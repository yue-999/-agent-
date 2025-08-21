from django.db import connection

class UserMapper:
    def __init__(self,table_name = 'users'):
        self.table_name = table_name

    def login(self,username,password):
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT id, password FROM {self.table_name} WHERE username = %s",
                [username]
            )
            columns = [col[0] for col in cursor.description]
            user_id = cursor.fetchone()
        return user_id[0] if user_id else None



