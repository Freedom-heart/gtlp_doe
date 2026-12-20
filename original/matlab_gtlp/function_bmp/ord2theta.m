function [thetas] = ord2theta(orders,lambda,pitch,N)
[~,index] = prop_orders(lambda,pitch,N);
thetas = asind(lambda./N/pitch .* orders);
if numel(N)==1 || min(N)==1
    thetas(index) = nan;
else
    thetas(index,:) = [nan,nan];
end
