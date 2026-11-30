from pymongo import MongoClient
# from datetime import datetime , timezone

def mongodb_conn():
    client = MongoClient("mongodb://localhost:27017/")
    student_db = client["StudentDB"]

    collection = student_db.get_collection("StudentData")
    # for data in collection.find({}):
    #     print(data)
    return collection

mongodb_conn()



