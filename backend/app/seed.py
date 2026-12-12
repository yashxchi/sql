"""Sample database. Plain ANSI SQL that is valid on BOTH MySQL and SQL Server. — YASHXCHI"""

SEED_SQL = """
CREATE TABLE Departments (
  DepartmentID INT PRIMARY KEY,
  DepartmentName VARCHAR(50) NOT NULL UNIQUE,
  Location VARCHAR(50)
);
CREATE TABLE Employees (
  EmployeeID INT PRIMARY KEY,
  Name VARCHAR(100) NOT NULL,
  Age INT,
  Gender VARCHAR(10),
  Department VARCHAR(50),
  Salary DECIMAL(10,2)
);
CREATE TABLE Students (
  StudentID INT PRIMARY KEY,
  Name VARCHAR(100) NOT NULL,
  Age INT,
  Gender VARCHAR(10),
  Course VARCHAR(50),
  Marks INT,
  City VARCHAR(50)
);
INSERT INTO Departments (DepartmentID, DepartmentName, Location) VALUES
  (1, 'IT', 'Bengaluru'), (2, 'HR', 'Delhi'), (3, 'Finance', 'Mumbai'),
  (4, 'Sales', 'Pune'), (5, 'Marketing', 'Hyderabad'), (6, 'Legal', 'Chennai');
INSERT INTO Employees (EmployeeID, Name, Age, Gender, Department, Salary) VALUES
  (1, 'Aarav Sharma', 28, 'Male', 'IT', 65000.00),
  (2, 'Priya Singh', 32, 'Female', 'HR', 52000.00),
  (3, 'Rohan Verma', 45, 'Male', 'Finance', 88000.00),
  (4, 'Ananya Iyer', 26, 'Female', 'IT', 58000.00),
  (5, 'Vikram Mehta', 38, 'Male', 'Sales', 61000.00),
  (6, 'Sneha Kapoor', 29, 'Female', 'Marketing', 54000.00),
  (7, 'Arjun Nair', 41, 'Male', 'IT', 92000.00),
  (8, 'Kavya Reddy', 35, 'Female', 'Finance', 79000.00),
  (9, 'Rahul Gupta', 24, 'Male', 'Sales', 42000.00),
  (10, 'Meera Joshi', 50, 'Female', 'HR', 71000.00),
  (11, 'Karan Malhotra', 31, 'Male', 'Marketing', 57000.00),
  (12, 'Divya Patel', 27, 'Female', 'Sales', 46000.00);
INSERT INTO Students (StudentID, Name, Age, Gender, Course, Marks, City) VALUES
  (101, 'Ishaan Khanna', 19, 'Male', 'Computer Science', 88, 'Delhi'),
  (102, 'Diya Bansal', 20, 'Female', 'Mathematics', 92, 'Jaipur'),
  (103, 'Aditya Rawat', 21, 'Male', 'Physics', 74, 'Dehradun'),
  (104, 'Tanvi Desai', 19, 'Female', 'Computer Science', 95, 'Ahmedabad'),
  (105, 'Yuvraj Chauhan', 22, 'Male', 'Commerce', 67, 'Lucknow'),
  (106, 'Naina Bhatt', 20, 'Female', 'Commerce', 81, 'Noida'),
  (107, 'Harsh Tiwari', 21, 'Male', 'Mathematics', 58, 'Kanpur'),
  (108, 'Riya Menon', 20, 'Female', 'Physics', 79, 'Kochi'),
  (109, 'Kunal Saxena', 23, 'Male', 'Computer Science', 71, 'Agra'),
  (110, 'Pooja Yadav', 19, 'Female', 'Commerce', 86, 'Patna');
"""
