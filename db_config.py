import mysql.connector

def get_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",                # change if you use another MySQL user
        password="Shuchi@123",    # put your actual MySQL password here
        database="idea_incubator"
    )
