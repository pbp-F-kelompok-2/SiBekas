# API untuk SiBekas Mobile - Checkpoint 1

API Django REST Framework tersedia di `/api/v1/`, menggunakan model dan database web yang sama. Dokumentasi kontrak serta setup Flutter berada di [SiBekas-mobile/docs/api.md](https://github.com/pbp-F-kelompok-2/SiBekas-mobile/blob/main/docs/api.md).

| Modul | Endpoint dasar | Akses |
| --- | --- | --- |
| Product - Jehezkiel | GET `products/`, `products/<int:pk>/`, `categories/` | Publik |
| Profile - Rachelin | GET/PATCH `profile/`, GET `profile/favorites/` | Akun sendiri |
| Cart - Rheza | GET `cart/`, POST `cart/items/`, PATCH/DELETE `cart/items/<int:item_id>/` | Akun sendiri |
| Order - Faris | GET `orders/`, `orders/<uuid:pk>/`, `orders/seller-dashboard/` | Daftar dan detail sesuai `role=buyer`, `seller`, atau `staff`. Petugas hanya mengakses antrean ambil kampus |
| Order - Faris | POST `orders/checkout/preview/`, `orders/checkout/`, `orders/<uuid:pk>/actions/` | Ringkasan checkout dan tarif kurir, pembuatan pesanan, serta transisi status sesuai peran |
| Review - Alfan | GET `reviews/` | Publik; filter `mine=true` hanya untuk akun login |

Semua path di atas relatif terhadap `/api/v1/`. List DRF memakai `count`, `next`, `previous`, `results` dan paginasi 20 baris. Keranjang memakai `items`, `subtotal`, `total_items` berdasarkan `cart_summary` web.

POST `cart/items/` menerima `{"product": id, "quantity": n}` dan PATCH `cart/items/<int:item_id>/` menerima `{"quantity": n}`. Ketiga endpoint tulis keranjang mengembalikan isi keranjang terbaru. Jumlah di bawah 1, melebihi stok, atau produk milik sendiri ditolak dengan 400. Item keranjang akun lain menghasilkan 404.

Untuk checkout, kirim `item_ids` dan `delivery_method` (`pickup` atau `courier`) ke `orders/checkout/preview/`. Sertakan `destination_postal_code` untuk kurir. Preview mengembalikan `items`, `subtotal`, `checkout_token`, dan `quotes`. Kirim token checkout, pilihan barang, metode penerimaan dan data kontak ke `orders/checkout/`. Checkout kurir memakai `quote_token` dari tarif terpilih yang berlaku 15 menit. Kedua metode memakai `create_order` untuk memeriksa ulang harga dan stok. Request ulang dengan token checkout yang sama dapat memperoleh pesanan yang sudah dibuat.

Detail memuat `events` dan `allowed_actions`. Kirim `action` ke endpoint aksi dengan `role` yang sesuai. Pesanan kurir memerlukan `tracking_number` untuk `ship`. Pembeli dapat menggunakan `complete` setelah pesanan dikirim atau siap diambil. Aksi `cancel` mengembalikan stok sebelum pengiriman. Ringkasan dashboard penjual menghitung pesanan aktif, selesai, listing aktif, dan pendapatan dari item penjual.

POST `auth/login/` menerima JSON username/password akun website, menghasilkan token dan profil. Kirim `Authorization: Token <token>` melalui HTTPS pada request privat. POST `auth/logout/` mencabut token dengan respons 204. Token mobile ditambahkan tanpa menonaktifkan SessionAuthentication/CSRF website. Akun nonaktif ditolak; login dibatasi 10 request/menit per IP.

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test tests.test_mobile_api
python manage.py runserver
```

Migrasi memasang tabel token DRF. Pengujian kontrak API dasar ada di `tests/test_mobile_api.py`, pengujian mutasi keranjang ada di `tests/test_mobile_cart.py`, dan alur Order mobile ada di `order/test_mobile_order.py`.
