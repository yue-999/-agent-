# def add(val,list_pa=[]):
#     list_pa.append(val)
#     return list_pa
#
# list1 = add(10)
# list2 = add(123,[])
# list3 = add('a')
#
# [10, 'a']
# [123]
# [10, 'a']
#
#
# print(list1)
# print(list2)
# print(list3)
from functools import wraps

def my_logger(func):
    # @wraps(func)
    def wrapper(*args, **kwargs):
        """这是wrapper"""
        print("logged")
        return func(*args, **kwargs)
    return wrapper

@my_logger
def pro_data():
    """这是pro_data"""
    i = 0
    i += 1
    pass

print(pro_data.__name__)
print(pro_data.__doc__)