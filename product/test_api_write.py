from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from product.models import Category, Product

class ProductWriteAPITest(APITestCase):
    def test_seller_can_create_update_delete(self):
        U=get_user_model(); a=U.objects.create_user("a",password="x"); b=U.objects.create_user("b",password="x")
        c=Category.objects.create(name="Elektronik")
        body={"name":"HP","description":"bagus","price":1000,"stock":1,"condition":"good","category":c.id,"thumbnail":""}
        self.assertEqual(self.client.post("/api/v1/products/",body,format="json").status_code,401)
        self.client.force_authenticate(a)
        r=self.client.post("/api/v1/products/",body,format="json"); self.assertEqual(r.status_code,201,r.data)
        pid=r.data["id"]; self.assertEqual(Product.objects.get(pk=pid).seller,a)
        self.assertEqual(self.client.patch(f"/api/v1/products/{pid}/",{"price":2000},format="json").data["price"],2000)
        self.client.force_authenticate(b)
        self.assertEqual(self.client.patch(f"/api/v1/products/{pid}/",{"price":1},format="json").status_code,403)
        self.client.force_authenticate(a)
        self.assertEqual(self.client.delete(f"/api/v1/products/{pid}/").status_code,204)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/v1/products/").status_code,200)
