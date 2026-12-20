function [index,ord1,ord2] = ord2ind(orders,N)
% 转换order到order_index
% 1d 输入，输入orders=[a1,a2,a3,...]
% full order list: ord1
% 2d 输入，输入orders=[a1,b1;a2,b2;...]
% full order list: [ord1,ord2]

if min(N)==1
    % 识别出1*N或N*1的1D情况
    N = max(N);
end
% find order
if numel(N)>1
    index = zeros(1,size(orders,1));
    for ii=1:size(orders,1)
        idx1 = find(orders(ii,1) == (0:N(1)-1)-floor(N(1)/2));
        idx2 = find(orders(ii,2) == (0:N(2)-1)-floor(N(2)/2));
        index(ii) = sub2ind(N,idx1,idx2);
    end
    if nargout>1
        [ord2,ord1] = meshgrid(((0:N(2)-1)-floor(N(2)/2)), ((0:N(1)-1)-floor(N(1)/2)));
    end
else
    index = zeros(1,length(orders));
    ord1 = (0:N-1)-floor(N/2);
    for ii=1:length(orders)
        index(ii) = find(orders(ii) == ord1);
    end
end
end
